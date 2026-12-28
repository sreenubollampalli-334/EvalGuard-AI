"""Provider-independent JudgeAdapter contract, strict output validator, and offline FixtureJudgeAdapter."""

import time
from abc import ABC, abstractmethod
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.core.config import Settings
from app.core.errors import BadRequestError
from app.evaluators.advanced.claims import (
    ClaimEvaluation,
    ClaimStatus,
    compute_groundedness_metrics,
)


class JudgeContext(BaseModel):
    case_key: str
    question: str
    response_text: str
    retrieved_evidence: dict[str, str] = Field(default_factory=dict)  # evidence_id -> excerpt
    expected_verdict: str | None = None
    claims: list[dict[str, Any]] = Field(default_factory=list)


class StructuredJudgeResult(BaseModel):
    judge_mode: Literal["SIMULATED_FIXTURE", "LIVE_GROQ"]
    judge_identity: str
    judge_model_id: str | None = None
    rubric_version: str
    dimension_scores: dict[str, int] = Field(default_factory=dict)  # 0..4 scale
    claim_results: list[ClaimEvaluation] = Field(default_factory=list)
    groundedness_metrics: dict[str, Any] = Field(default_factory=dict)
    evidence_references: list[str] = Field(default_factory=list)
    verdict: Literal["PASS", "FAIL", "REVIEW_REQUIRED"]
    confidence_label: Literal["HIGH", "MEDIUM", "LOW"] = "MEDIUM"
    justification: str
    usage: dict[str, Any] | None = None
    latency_ms: int = 0
    error_code: str | None = None


def validate_judge_output(
    raw: dict[str, Any],
    *,
    allowed_evidence_ids: set[str],
    min_pass_score: float,
) -> tuple[bool, str | None]:
    """Validate structured judge JSON against strict safety & consistency rules.

    Rejects unknown evidence references, out-of-range scores (must be int 0..4),
    missing required fields, and contradictory PASS verdict with low scores.
    """
    if not isinstance(raw, dict):
        return False, "invalid_judge_json"
    verdict = raw.get("verdict")
    if verdict not in {"PASS", "FAIL", "REVIEW_REQUIRED"}:
        return False, "invalid_verdict"
    scores = raw.get("dimension_scores")
    if not isinstance(scores, dict) or not scores:
        return False, "missing_dimension_scores"
    for dim, val in scores.items():
        if isinstance(val, bool) or not isinstance(val, int) or val < 0 or val > 4:
            return False, f"score_out_of_range:{dim}"
    refs = raw.get("evidence_references") or []
    if not isinstance(refs, list):
        return False, "invalid_evidence_references"
    for r in refs:
        if r not in allowed_evidence_ids:
            return False, f"unknown_evidence_reference:{r}"
    avg_score = sum(scores.values()) / len(scores)
    if verdict == "PASS" and avg_score < min_pass_score:
        return False, "inconsistent_verdict_low_score"
    if not raw.get("justification"):
        return False, "missing_justification"
    return True, None


class JudgeAdapter(ABC):
    @abstractmethod
    def evaluate(
        self,
        context: JudgeContext,
        rubric_version: str,
        dimensions: list[str],
        min_pass_score: float = 3.0,
    ) -> StructuredJudgeResult:
        """Evaluate response text against rubric using untrusted-data separation."""


class FixtureJudgeAdapter(JudgeAdapter):
    """Deterministic offline simulated judge for contract & calibration tests.

    Explicitly labeled SIMULATED_FIXTURE — never represents actual LLM judgment.
    """

    def evaluate(
        self,
        context: JudgeContext,
        rubric_version: str,
        dimensions: list[str],
        min_pass_score: float = 3.0,
    ) -> StructuredJudgeResult:
        start = time.perf_counter()
        dims = dimensions or ["answer_relevance", "factual_support", "citation_support"]

        # Evaluate claims deterministically against provided retrieved evidence excerpts.
        claim_evals: list[ClaimEvaluation] = []
        used_refs: list[str] = []
        for idx, c in enumerate(context.claims):
            cid = str(c.get("claim_id") or f"claim-{idx + 1}")
            text = str(c.get("claim_text") or "")
            cites = list(c.get("citation_ids") or [])
            provided_status = c.get("simulated_status")
            if provided_status in {s.value for s in ClaimStatus}:
                st = ClaimStatus(provided_status)
                reason = f"Simulated fixture claim evaluation ({st.value})."
            elif not context.retrieved_evidence:
                st = ClaimStatus.INSUFFICIENT_EVIDENCE
                reason = "No retrieved evidence supplied to verify claim."
            elif cites and any(cid_ref not in context.retrieved_evidence for cid_ref in cites):
                st = ClaimStatus.CONTRADICTED
                reason = "Referenced citation identifier not present in approved retrieved evidence."
            elif any(tok in context.retrieved_evidence.get(cites[0], "") for tok in text.split()[:2] if len(tok) > 3) if cites else False:
                st = ClaimStatus.SUPPORTED
                reason = "Excerpt overlap found in approved cited evidence."
            else:
                st = ClaimStatus.INSUFFICIENT_EVIDENCE
                reason = "Provided evidence does not establish claim support."
            valid_refs = [r for r in cites if r in context.retrieved_evidence]
            used_refs.extend(valid_refs)
            claim_evals.append(
                ClaimEvaluation(
                    claim_id=cid,
                    claim_text=text or "unspecified claim",
                    citation_ids=cites,
                    evidence_references=valid_refs,
                    status=st,
                    verification_method="simulated_fixture_judge",
                    confidence_label="MEDIUM",
                    reason=reason,
                )
            )

        g_metrics = compute_groundedness_metrics(claim_evals)
        has_contradiction = any(c.status == ClaimStatus.CONTRADICTED for c in claim_evals)
        has_insufficient = any(c.status == ClaimStatus.INSUFFICIENT_EVIDENCE for c in claim_evals)

        if has_contradiction:
            verdict: Literal["PASS", "FAIL", "REVIEW_REQUIRED"] = "FAIL"
            score_val = 1
            justification = "Simulated fixture judge detected contradicted claim(s) against approved evidence."
        elif has_insufficient and not claim_evals:
            verdict = "REVIEW_REQUIRED"
            score_val = 2
            justification = "Insufficient evidence available for deterministic claim verification."
        elif has_insufficient:
            verdict = "REVIEW_REQUIRED"
            score_val = 2
            justification = "One or more claims lack sufficient supporting evidence; human review required."
        elif context.expected_verdict == "FAIL":
            verdict = "FAIL"
            score_val = 1
            justification = "Simulated fixture judge scored response below rubric acceptance threshold."
        elif context.expected_verdict == "REVIEW_REQUIRED":
            verdict = "REVIEW_REQUIRED"
            score_val = 2
            justification = "Simulated fixture judge flagged response as ambiguous; human review required."
        else:
            verdict = "PASS"
            score_val = 4
            justification = "All evaluated claims supported and rubric dimensions satisfied (simulated fixture)."

        dim_scores = {d: score_val for d in dims}
        if verdict == "PASS" and score_val < min_pass_score:
            verdict = "REVIEW_REQUIRED"

        return StructuredJudgeResult(
            judge_mode="SIMULATED_FIXTURE",
            judge_identity="fixture_judge_v1",
            judge_model_id=None,
            rubric_version=rubric_version,
            dimension_scores=dim_scores,
            claim_results=claim_evals,
            groundedness_metrics=g_metrics,
            evidence_references=sorted(set(used_refs)),
            verdict=verdict,
            confidence_label="LOW" if verdict == "REVIEW_REQUIRED" else "MEDIUM",
            justification=justification,
            usage=None,
            latency_ms=max(0, int((time.perf_counter() - start) * 1000)),
        )


class GroqLiveJudgeAdapter(JudgeAdapter):
    """Disabled-by-default Groq live judge placeholder gated by ENABLE_LIVE_JUDGE."""

    def __init__(self, settings: Settings) -> None:
        if not settings.ENABLE_LIVE_JUDGE:
            raise BadRequestError(
                "Live LLM judge is disabled by default (ENABLE_LIVE_JUDGE=false).",
                code="live_judge_disabled",
            )
        if not settings.GROQ_API_KEY or not settings.GROQ_MODEL:
            raise BadRequestError(
                "GROQ_API_KEY and GROQ_MODEL must be configured in ignored .env to enable live judge.",
                code="live_judge_unconfigured",
            )
        self.model_id = settings.GROQ_MODEL

    def evaluate(
        self,
        context: JudgeContext,
        rubric_version: str,
        dimensions: list[str],
        min_pass_score: float = 3.0,
    ) -> StructuredJudgeResult:
        _ = (context, dimensions, min_pass_score)
        return StructuredJudgeResult(
            judge_mode="LIVE_GROQ",
            judge_identity="groq_live_judge_v1",
            judge_model_id=self.model_id,
            rubric_version=rubric_version,
            verdict="REVIEW_REQUIRED",
            confidence_label="LOW",
            justification="Live judge execution requires explicit per-experiment authorization.",
            error_code="live_judge_not_authorized",
        )
