"""FinSight AI target adapters: FINSIGHT_REPLAY (offline) and FINSIGHT_LIVE_LOCAL (loopback HTTP).

Integrates strictly with verified FinSight AI API contracts:
- POST /api/research (202 Accepted)
- GET  /api/research/{research_id}
- GET  /api/research/{research_id}/events
- GET  /api/reports/{research_id}
"""

import json
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx
from pydantic import ValidationError

from app.adapters.base import AdapterContext, NormalizedResult, TargetAdapter, ToolEvent
from app.core.config import REPO_ROOT, Settings
from app.core.errors import BadRequestError
from app.core.logging import sanitize_mapping

ALLOWED_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})

APPROVED_FINSIGHT_REPLAY_FILES: dict[str, Path] = {
    "finsight_replay_baseline_v1": (
        REPO_ROOT / "evaluation" / "fixtures" / "finsight_replay_baseline_v1.json"
    ).resolve(),
    "finsight_replay_defective_v2": (
        REPO_ROOT / "evaluation" / "fixtures" / "finsight_replay_defective_v2.json"
    ).resolve(),
    "finsight_mut_value_v1": (
        REPO_ROOT / "evaluation" / "fixtures" / "finsight_mut_value_v1.json"
    ).resolve(),
    "finsight_mut_period_v1": (
        REPO_ROOT / "evaluation" / "fixtures" / "finsight_mut_period_v1.json"
    ).resolve(),
    "finsight_mut_unit_v1": (
        REPO_ROOT / "evaluation" / "fixtures" / "finsight_mut_unit_v1.json"
    ).resolve(),
    "finsight_mut_citation_v1": (
        REPO_ROOT / "evaluation" / "fixtures" / "finsight_mut_citation_v1.json"
    ).resolve(),
}


def validate_loopback_base_url(base_url: str) -> str:
    """Allow only explicit loopback HTTP(S) destinations (no SSRF, no credentials in URL)."""
    cleaned = base_url.strip().rstrip("/")
    if not cleaned:
        raise BadRequestError("FINSIGHT_BASE_URL is not configured.", code="finsight_url_missing")
    parsed = urlsplit(cleaned)
    if parsed.scheme not in {"http", "https"}:
        raise BadRequestError("FinSight URL must use http or https.", code="finsight_invalid_scheme")
    if parsed.username or parsed.password:
        raise BadRequestError("Credentials must not be embedded in FinSight URL.", code="finsight_url_creds")
    hostname = (parsed.hostname or "").lower()
    if hostname not in ALLOWED_LOOPBACK_HOSTS:
        raise BadRequestError(
            f"FinSight live target host '{hostname}' is not an approved loopback address.",
            code="finsight_host_not_allowed",
        )
    return cleaned


def resolve_finsight_replay_file(replay_key: str) -> Path:
    if not replay_key or "/" in replay_key or "\\" in replay_key or ".." in replay_key:
        raise BadRequestError("Invalid FinSight replay key.", code="invalid_replay_key")
    path = APPROVED_FINSIGHT_REPLAY_FILES.get(replay_key)
    if path is None:
        raise BadRequestError(
            f"Unknown FinSight replay key '{replay_key}'. Allowed: {sorted(APPROVED_FINSIGHT_REPLAY_FILES)}.",
            code="unknown_replay_key",
        )
    return path


class FinSightReplayAdapter(TargetAdapter):
    """Offline replay adapter using sanitized captured FinSight evidence artifacts."""

    def __init__(self, replay_key: str = "finsight_replay_baseline_v1") -> None:
        self.replay_key = replay_key
        self._path = resolve_finsight_replay_file(replay_key)
        self._artifact: dict[str, Any] | None = None

    def _load(self) -> dict[str, Any]:
        if self._artifact is None:
            data = json.loads(self._path.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or "responses" not in data:
                raise BadRequestError("Invalid FinSight replay artifact format.", code="invalid_replay_artifact")
            self._artifact = data
        return self._artifact

    def run(self, context: AdapterContext, case_input: dict[str, Any]) -> NormalizedResult:
        start = time.perf_counter()
        _ = case_input
        artifact = self._load()
        entry = (artifact.get("responses") or {}).get(context.case_key)
        elapsed_ms = max(0, int((time.perf_counter() - start) * 1000))

        if entry is None:
            return NormalizedResult(
                output=None,
                target_status="error",
                error_code="replay_entry_missing",
                elapsed_ms=elapsed_ms,
                evidence_metadata={"replay_key": self.replay_key, "case_key": context.case_key},
            )

        tool_events = [ToolEvent.model_validate(ev) for ev in (entry.get("tool_events") or [])]
        meta = sanitize_mapping(
            {
                "mode": "FINSIGHT_REPLAY",
                "replay_key": self.replay_key,
                "capture_id": entry.get("capture_id"),
                "finsight_git_revision": artifact.get("finsight_git_revision"),
                "deliberately_modified": bool(artifact.get("deliberately_modified_mutation", False)),
                "accession": entry.get("accession"),
                "period_end": entry.get("period_end"),
            }
        )
        return NormalizedResult(
            output=entry.get("output"),
            citation_ids=list(entry.get("citation_ids") or []),
            tool_events=tool_events,
            target_status=entry.get("target_status", "ok"),
            error_code=entry.get("error_code"),
            elapsed_ms=int(entry.get("duration_ms", elapsed_ms)),
            usage=entry.get("usage"),  # Unknown usage remains None, never fabricated 0
            model_id=entry.get("model_id") or artifact.get("model_id"),
            evidence_metadata=meta,
        )


class FinSightLiveLocalAdapter(TargetAdapter):
    """Authorized loopback-only HTTP adapter for a running local FinSight AI backend.

    Never retries uncertain POST /api/research dispatches automatically.
    Disables redirects so requests cannot escape approved loopback hosts.
    """

    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if not settings.ENABLE_FINSIGHT_LIVE:
            raise BadRequestError(
                "FinSight live local integration is disabled (ENABLE_FINSIGHT_LIVE=false).",
                code="finsight_live_disabled",
            )
        self.base_url = validate_loopback_base_url(settings.FINSIGHT_BASE_URL)
        self._token = settings.FINSIGHT_ACCESS_TOKEN
        self.connect_timeout = settings.FINSIGHT_CONNECT_TIMEOUT_SECONDS
        self.research_timeout = settings.FINSIGHT_RESEARCH_TIMEOUT_SECONDS
        self.max_poll_attempts = settings.FINSIGHT_MAX_POLL_ATTEMPTS
        self.poll_interval = settings.FINSIGHT_POLL_INTERVAL_SECONDS
        self._transport = transport

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        return headers

    def _normalize_report(
        self,
        report: dict[str, Any],
        events: list[dict[str, Any]],
        research_id: str,
        elapsed_ms: int,
    ) -> NormalizedResult:
        citations: list[str] = []
        for c in report.get("citations") or []:
            acc = c.get("accession_number") or c.get("document_id") or c.get("citation_id")
            if acc:
                citations.append(str(acc))

        output: Any = {
            "executive_summary": report.get("executive_summary"),
            "status": report.get("status"),
            "financial_metrics": report.get("financial_metrics") or [],
            "financial_calculations": report.get("financial_calculations") or [],
        }
        metrics = report.get("financial_metrics") or []
        calcs = report.get("financial_calculations") or []
        if metrics:
            m = metrics[0]
            output["value"] = m.get("value")
            output["unit"] = m.get("unit")
            output["period"] = f"FY{m.get('fiscal_year')}" if m.get("fiscal_year") else None
        elif calcs:
            c = calcs[0]
            output["value"] = c.get("value")
            output["unit"] = c.get("unit")
            output["period"] = f"FY{c.get('fiscal_year')}" if c.get("fiscal_year") else None

        # Strictly validate source event sequences (do not silently mask invalid/duplicate histories).
        parsed_events: list[tuple[int, dict[str, Any]]] = []
        seen_source_seqs: set[int] = set()
        raw_source_seqs: list[int] = []
        for ev in events:
            raw_seq = ev.get("sequence")
            if isinstance(raw_seq, bool) or not isinstance(raw_seq, int) or raw_seq < 0:
                return NormalizedResult(
                    output=output,
                    citation_ids=sorted(set(citations)),
                    target_status="malformed",
                    error_code="normalization_validation_error",
                    elapsed_ms=elapsed_ms,
                    usage=report.get("execution_statistics") or None,
                    model_id=report.get("model_id"),
                    evidence_metadata={
                        "mode": "FINSIGHT_LIVE_LOCAL",
                        "external_research_id": research_id,
                        "validation_detail": "invalid_source_event_sequence",
                    },
                )
            if raw_seq in seen_source_seqs:
                return NormalizedResult(
                    output=output,
                    citation_ids=sorted(set(citations)),
                    target_status="malformed",
                    error_code="normalization_validation_error",
                    elapsed_ms=elapsed_ms,
                    usage=report.get("execution_statistics") or None,
                    model_id=report.get("model_id"),
                    evidence_metadata={
                        "mode": "FINSIGHT_LIVE_LOCAL",
                        "external_research_id": research_id,
                        "validation_detail": "duplicate_source_event_sequence",
                    },
                )
            seen_source_seqs.add(raw_seq)
            raw_source_seqs.append(raw_seq)
            parsed_events.append((raw_seq, ev))

        source_was_sorted = raw_source_seqs == sorted(raw_source_seqs)
        parsed_events.sort(key=lambda pair: pair[0])

        tool_events = [
            ToolEvent(
                sequence=src_seq + 1,
                tool_name=str(ev.get("agent_name") or ev.get("event_type") or "finsight_agent"),
                event_type=str(ev.get("event_type") or "agent_event"),
                status="completed" if not ev.get("error_code") else "failed",
            )
            for src_seq, ev in parsed_events
        ]

        return NormalizedResult(
            output=output,
            citation_ids=sorted(set(citations)),
            tool_events=tool_events,
            target_status="ok" if report.get("status") == "completed" else "error",
            error_code=None if report.get("status") == "completed" else str(report.get("status") or "incomplete"),
            elapsed_ms=elapsed_ms,
            usage=report.get("execution_statistics") or None,
            model_id=report.get("model_id"),
            evidence_metadata={
                "mode": "FINSIGHT_LIVE_LOCAL",
                "external_research_id": research_id,
                "source_event_sequences": [src_seq for src_seq, _ in parsed_events],
                "source_events_in_order": source_was_sorted,
            },
        )

    def run(self, context: AdapterContext, case_input: dict[str, Any]) -> NormalizedResult:
        _ = context
        start = time.perf_counter()
        timeout = httpx.Timeout(
            connect=self.connect_timeout,
            read=self.research_timeout,
            write=self.connect_timeout,
            pool=self.connect_timeout,
        )
        req_payload = {
            "question": case_input.get("question", ""),
            "tickers": case_input.get("tickers") or [],
            "fiscal_year": case_input.get("fiscal_year"),
            "metrics": case_input.get("metrics") or [],
        }

        try:
            with httpx.Client(
                base_url=self.base_url,
                headers=self._headers(),
                timeout=timeout,
                follow_redirects=False,
                transport=self._transport,
            ) as client:
                # Single dispatch — never retry uncertain POST /api/research automatically.
                create_resp = client.post("/api/research", json=req_payload)
                if create_resp.status_code in {301, 302, 303, 307, 308}:
                    return NormalizedResult(
                        target_status="error",
                        error_code="redirect_rejected",
                        elapsed_ms=int((time.perf_counter() - start) * 1000),
                    )
                if create_resp.status_code in {401, 403}:
                    return NormalizedResult(
                        target_status="error",
                        error_code="finsight_auth_failed",
                        elapsed_ms=int((time.perf_counter() - start) * 1000),
                    )
                if create_resp.status_code == 429:
                    return NormalizedResult(
                        target_status="error",
                        error_code="finsight_rate_limited",
                        elapsed_ms=int((time.perf_counter() - start) * 1000),
                    )
                if create_resp.status_code >= 400:
                    return NormalizedResult(
                        target_status="error",
                        error_code=f"finsight_http_{create_resp.status_code}",
                        elapsed_ms=int((time.perf_counter() - start) * 1000),
                    )

                job = create_resp.json()
                research_id = str(job.get("research_id") or "")
                if not research_id:
                    return NormalizedResult(
                        target_status="malformed",
                        error_code="missing_research_id",
                        elapsed_ms=int((time.perf_counter() - start) * 1000),
                    )

                # Bounded polling loop.
                status_val = str(job.get("status") or "").lower()
                for _ in range(self.max_poll_attempts):
                    if status_val in {"completed", "partial", "insufficient_evidence", "failed", "cancelled"}:
                        break
                    if (time.perf_counter() - start) >= self.research_timeout:
                        return NormalizedResult(
                            target_status="timeout",
                            error_code="unknown_completion_timeout",
                            elapsed_ms=int((time.perf_counter() - start) * 1000),
                            evidence_metadata={"external_research_id": research_id},
                        )
                    time.sleep(self.poll_interval)
                    poll_resp = client.get(f"/api/research/{research_id}")
                    if poll_resp.status_code >= 400:
                        return NormalizedResult(
                            target_status="error",
                            error_code=f"poll_http_{poll_resp.status_code}",
                            elapsed_ms=int((time.perf_counter() - start) * 1000),
                            evidence_metadata={"external_research_id": research_id},
                        )
                    status_val = str(poll_resp.json().get("status") or "").lower()
                else:
                    if status_val not in {"completed", "partial", "insufficient_evidence", "failed", "cancelled"}:
                        return NormalizedResult(
                            target_status="timeout",
                            error_code="unknown_completion_max_polls",
                            elapsed_ms=int((time.perf_counter() - start) * 1000),
                            evidence_metadata={"external_research_id": research_id},
                        )

                rep_resp = client.get(f"/api/reports/{research_id}")
                if rep_resp.status_code >= 400:
                    return NormalizedResult(
                        target_status="error",
                        error_code=f"report_http_{rep_resp.status_code}",
                        elapsed_ms=int((time.perf_counter() - start) * 1000),
                        evidence_metadata={"external_research_id": research_id},
                    )
                events_resp = client.get(f"/api/research/{research_id}/events")
                events = (events_resp.json().get("events") or []) if events_resp.status_code == 200 else []
                return self._normalize_report(
                    rep_resp.json(),
                    events,
                    research_id,
                    int((time.perf_counter() - start) * 1000),
                )
        except httpx.TimeoutException:
            return NormalizedResult(
                target_status="timeout",
                error_code="finsight_timeout",
                elapsed_ms=int((time.perf_counter() - start) * 1000),
            )
        except (httpx.ConnectError, httpx.HTTPError):
            return NormalizedResult(
                target_status="error",
                error_code="finsight_connection_error",
                elapsed_ms=int((time.perf_counter() - start) * 1000),
            )
        except json.JSONDecodeError:
            return NormalizedResult(
                target_status="malformed",
                error_code="invalid_json_response",
                elapsed_ms=int((time.perf_counter() - start) * 1000),
            )
        except ValidationError:
            return NormalizedResult(
                target_status="malformed",
                error_code="normalization_validation_error",
                elapsed_ms=int((time.perf_counter() - start) * 1000),
            )
        except ValueError:
            return NormalizedResult(
                target_status="malformed",
                error_code="invalid_json_response",
                elapsed_ms=int((time.perf_counter() - start) * 1000),
            )
