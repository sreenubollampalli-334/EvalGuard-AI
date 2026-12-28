"""Claim-level evidence verification and RAG groundedness metrics (Layer 2)."""

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class ClaimStatus(StrEnum):
    SUPPORTED = "SUPPORTED"
    CONTRADICTED = "CONTRADICTED"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    NOT_ASSESSED = "NOT_ASSESSED"


class ClaimEvaluation(BaseModel):
    claim_id: str = Field(..., min_length=1, max_length=64)
    claim_text: str = Field(..., min_length=1, max_length=2000)
    claim_category: str = Field(default="factual", max_length=60)
    citation_ids: list[str] = Field(default_factory=list)
    evidence_references: list[str] = Field(default_factory=list)
    evidence_excerpt: str | None = Field(default=None, max_length=2000)
    status: ClaimStatus
    verification_method: str = Field(default="deterministic", max_length=60)
    confidence_label: str = Field(default="MEDIUM", max_length=20)
    reason: str = Field(..., max_length=1000)


def compute_groundedness_metrics(claims: list[ClaimEvaluation]) -> dict[str, Any]:
    """Calculate groundedness and coverage metrics; returns None when denominator is zero.

    Never drops unsupported or unassessed claims to inflate groundedness scores.
    """
    total = len(claims)
    supported = sum(1 for c in claims if c.status == ClaimStatus.SUPPORTED)
    contradicted = sum(1 for c in claims if c.status == ClaimStatus.CONTRADICTED)
    insufficient = sum(1 for c in claims if c.status == ClaimStatus.INSUFFICIENT_EVIDENCE)
    unassessed = sum(1 for c in claims if c.status == ClaimStatus.NOT_ASSESSED)
    assessed = supported + contradicted + insufficient

    cited_claims = [c for c in claims if c.citation_ids]
    cited_supported = sum(1 for c in cited_claims if c.status == ClaimStatus.SUPPORTED)

    return {
        "total_claims": total,
        "assessed_claims": assessed,
        "supported_claims": supported,
        "contradicted_claims": contradicted,
        "insufficient_evidence_claims": insufficient,
        "unassessed_claims": unassessed,
        "grounded_claim_rate": round(supported / total, 4) if total > 0 else None,
        "assessed_grounded_rate": round(supported / assessed, 4) if assessed > 0 else None,
        "claim_assessment_coverage": round(assessed / total, 4) if total > 0 else None,
        "citation_support_rate": (
            round(cited_supported / len(cited_claims), 4) if cited_claims else None
        ),
    }
