"""Machine-readable JSON and escaped JUnit XML report generators."""

import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def build_json_report(
    *,
    project_id: str,
    baseline_run: dict[str, Any],
    candidate_run: dict[str, Any],
    comparison: dict[str, Any],
    comparison_cases: list[dict[str, Any]],
    decision: dict[str, Any],
    exit_code: int,
) -> dict[str, Any]:
    summary = comparison.get("immutable_summary_json") or {}
    cand_summary = candidate_run.get("summary") or {}
    return {
        "schema_version": "evalguard.ci.report.v1",
        "generated_at": datetime.now(UTC).isoformat(),
        "provenance": {
            "source": "evalguard-sdk-cli",
            "algorithm_version": comparison.get("algorithm_version"),
            "mode": candidate_run.get("mode"),
        },
        "project_id": project_id,
        "baseline_run_id": baseline_run.get("id"),
        "candidate_run_id": candidate_run.get("id"),
        "baseline_target_version_id": baseline_run.get("target_version_id"),
        "candidate_target_version_id": candidate_run.get("target_version_id"),
        "dataset_sha256": candidate_run.get("dataset_sha256"),
        "evaluator_sha256": candidate_run.get("evaluator_sha256"),
        "comparison_id": comparison.get("id"),
        "release_decision_id": decision.get("id"),
        "release_policy_id": decision.get("release_policy_id"),
        "recommendation": decision.get("recommendation"),
        "reasons": decision.get("reasons_json") or [],
        "exit_code": exit_code,
        "human_sign_off_status": decision.get("sign_off_status"),
        "counts": {
            "total_cases": cand_summary.get("total_cases", len(comparison_cases)),
            "matched_cases": summary.get("matched_cases"),
            "regressions": summary.get("regression_count", summary.get("regressions")),
            "critical_failures": cand_summary.get("critical_failed_assertions"),
            "incomplete_or_unresolved": sum(
                1
                for c in comparison_cases
                if c.get("candidate_status")
                in {"PENDING", "RUNNING", "REVIEW_REQUIRED", "INTERRUPTED", "PROVIDER_BLOCKED", "CANCELLED"}
            ),
            "evaluation_coverage": cand_summary.get("evaluation_coverage"),
        },
        "cases": [
            {
                "test_case_id": c.get("test_case_id"),
                "baseline_status": c.get("baseline_status"),
                "candidate_status": c.get("candidate_status"),
                "classification": c.get("classification"),
                "criticality": c.get("criticality"),
            }
            for c in comparison_cases
        ],
    }


def render_junit_xml(report: dict[str, Any]) -> str:
    """Render JUnit-compatible XML with safe ElementTree escaping.

    Never treats unexecuted or unresolved cases as passed.
    """
    cases = report.get("cases") or []
    failures = 0
    errors = 0
    skipped = 0

    suite = ET.Element("testsuite")
    suite.set("name", f"evalguard-{report.get('project_id', 'unknown')}")
    suite.set("timestamp", str(report.get("generated_at", "")))

    for case in cases:
        tc = ET.SubElement(suite, "testcase")
        tc.set("classname", f"evalguard.{report.get('provenance', {}).get('mode', 'OFFLINE')}")
        tc.set("name", str(case.get("test_case_id") or "unknown"))
        cand_status = str(case.get("candidate_status") or "UNKNOWN")
        classification = str(case.get("classification") or "")
        criticality = str(case.get("criticality") or "")

        if cand_status == "PASSED" and classification != "REGRESSION":
            continue
        if cand_status in {"FAILED"} or classification == "REGRESSION":
            failures += 1
            el = ET.SubElement(tc, "failure")
            el.set("type", classification or cand_status)
            el.set("message", f"candidate={cand_status} criticality={criticality}")
            el.text = f"baseline={case.get('baseline_status')} candidate={cand_status} classification={classification}"
        elif cand_status in {"INTERRUPTED", "PROVIDER_BLOCKED", "CANCELLED", "PENDING", "RUNNING"}:
            errors += 1
            el = ET.SubElement(tc, "error")
            el.set("type", cand_status)
            el.set("message", f"Incomplete or error execution: {cand_status}")
            el.text = f"Case did not complete cleanly: {cand_status}"
        else:
            skipped += 1
            el = ET.SubElement(tc, "skipped")
            el.set("message", f"Unresolved/review status: {cand_status}")

    suite.set("tests", str(len(cases)))
    suite.set("failures", str(failures))
    suite.set("errors", str(errors))
    suite.set("skipped", str(skipped))

    return ET.tostring(suite, encoding="unicode", xml_declaration=True)


def safe_write_file(path: Path, content: str | bytes, *, overwrite: bool = False) -> Path:
    resolved = path.resolve()
    resolved.parent.mkdir(parents=True, exist_ok=True)
    if resolved.exists() and not overwrite:
        raise FileExistsError(f"Refusing to overwrite existing file without --overwrite: {resolved}")
    if isinstance(content, bytes):
        resolved.write_bytes(content)
    else:
        resolved.write_text(content, encoding="utf-8")
    return resolved
