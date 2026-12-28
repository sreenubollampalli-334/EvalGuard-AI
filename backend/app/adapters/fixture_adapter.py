"""Offline server-controlled FixtureAdapter (no network, no arbitrary paths)."""

import json
import time
from pathlib import Path
from typing import Any

from app.adapters.base import AdapterContext, NormalizedResult, TargetAdapter, ToolEvent
from app.core.config import REPO_ROOT
from app.core.errors import BadRequestError
from app.core.logging import sanitize_mapping

# Explicitly approved server-controlled fixture store mapping (prevents path traversal).
APPROVED_FIXTURE_FILES: dict[str, Path] = {
    "phase3_default_v1": (
        REPO_ROOT / "evaluation" / "fixtures" / "phase3_fixture_outputs.json"
    ).resolve(),
    "phase5_baseline_v1": (
        REPO_ROOT / "evaluation" / "fixtures" / "phase5_baseline_v1.json"
    ).resolve(),
    "phase5_candidate_defective_v2": (
        REPO_ROOT / "evaluation" / "fixtures" / "phase5_candidate_defective_v2.json"
    ).resolve(),
    "phase5_candidate_fixed_v3": (
        REPO_ROOT / "evaluation" / "fixtures" / "phase5_candidate_fixed_v3.json"
    ).resolve(),
    "mut_fix_num_v1": (
        REPO_ROOT / "evaluation" / "fixtures" / "mut_fix_num_v1.json"
    ).resolve(),
    "mut_fix_json_v1": (
        REPO_ROOT / "evaluation" / "fixtures" / "mut_fix_json_v1.json"
    ).resolve(),
    "mut_fix_tool_v1": (
        REPO_ROOT / "evaluation" / "fixtures" / "mut_fix_tool_v1.json"
    ).resolve(),
}


def resolve_fixture_file(fixture_key: str) -> Path:
    """Resolve an approved fixture key safely without allowing user-supplied filesystem paths."""
    if not fixture_key or "/" in fixture_key or "\\" in fixture_key or ".." in fixture_key:
        raise BadRequestError("Invalid fixture key.", code="invalid_fixture_key")
    path = APPROVED_FIXTURE_FILES.get(fixture_key)
    if path is None:
        raise BadRequestError(
            f"Unknown fixture key '{fixture_key}'. Allowed: {sorted(APPROVED_FIXTURE_FILES)}.",
            code="unknown_fixture_key",
        )
    allowed_root = (REPO_ROOT / "evaluation" / "fixtures").resolve()
    if allowed_root not in path.parents:
        raise BadRequestError("Fixture path escapes approved directory.", code="invalid_fixture_path")
    return path


class FixtureAdapter(TargetAdapter):
    """Offline adapter serving observed responses strictly separate from expected outcomes."""

    def __init__(self, fixture_key: str = "phase3_default_v1") -> None:
        self.fixture_key = fixture_key
        self._path = resolve_fixture_file(fixture_key)
        self._responses: dict[str, dict[str, Any]] | None = None

    def _load(self) -> dict[str, dict[str, Any]]:
        if self._responses is None:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise BadRequestError("Fixture store must be a JSON object.", code="invalid_fixture_store")
            self._responses = raw
        return self._responses

    def run(self, context: AdapterContext, case_input: dict[str, Any]) -> NormalizedResult:
        start = time.perf_counter()
        _ = case_input  # Observed fixture output comes strictly from the fixture response store.
        responses = self._load()
        entry = responses.get(context.case_key)
        elapsed_ms = max(0, int((time.perf_counter() - start) * 1000))

        if entry is None:
            return NormalizedResult(
                output=None,
                target_status="error",
                error_code="fixture_response_missing",
                elapsed_ms=elapsed_ms,
                evidence_metadata={"fixture_key": self.fixture_key, "case_key": context.case_key},
            )

        raw_events = entry.get("tool_events") or []
        tool_events = [ToolEvent.model_validate(ev) for ev in raw_events]
        # Bounded simulated delay for testing cancellation/streaming (never > 1000ms).
        delay_ms = int(entry.get("delay_ms") or 0)
        if delay_ms > 0:
            time.sleep(min(delay_ms, 1000) / 1000.0)
        metadata = sanitize_mapping(
            {
                "fixture_key": self.fixture_key,
                "response_id": entry.get("response_id"),
                "source": "offline_fixture_store",
            }
        )
        return NormalizedResult(
            output=entry.get("output"),
            raw_output=entry.get("raw_output"),
            citation_ids=list(entry.get("citation_ids") or []),
            tool_events=tool_events,
            target_status=entry.get("target_status", "ok"),
            error_code=entry.get("error_code"),
            elapsed_ms=elapsed_ms,
            usage=entry.get("usage"),
            model_id=entry.get("model_id"),
            evidence_metadata=metadata,
        )
