"""Command-line interface for EvalGuard AI (``evalguard``).

Exit code contract:
  0: Release evaluation requirements satisfied (ELIGIBLE), or utility command succeeded.
  1: Release gate NO_GO (regression, critical failure, or unmet mandatory criteria).
  2: REVIEW_NEEDED or incomplete required evidence.
  3: Configuration, authentication, connection, timeout, or execution error.
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from evalguard.auth import get_base_url, resolve_access_token, resolve_login_credentials
from evalguard.client import EvalGuardClient
from evalguard.exceptions import (
    EvalGuardAPIError,
    EvalGuardAuthError,
    EvalGuardConfigError,
    EvalGuardError,
    EvalGuardTimeoutError,
)
from evalguard.models import EvaluationConfig
from evalguard.reports import build_json_report, render_junit_xml, safe_write_file

EXIT_OK = 0
EXIT_NO_GO = 1
EXIT_REVIEW_NEEDED = 2
EXIT_ERROR = 3


def recommendation_to_exit_code(recommendation: str | None) -> int:
    rec = (recommendation or "").upper()
    if rec == "ELIGIBLE":
        return EXIT_OK
    if rec == "NO_GO":
        return EXIT_NO_GO
    if rec == "REVIEW_NEEDED":
        return EXIT_REVIEW_NEEDED
    return EXIT_ERROR


def _print(data: Any, *, as_json: bool) -> None:
    if as_json:
        print(json.dumps(data, indent=2, default=str))
    elif isinstance(data, dict):
        for k, v in data.items():
            print(f"{k}: {v}")
    else:
        print(data)


def _make_client(args: argparse.Namespace, *, require_auth: bool = True) -> EvalGuardClient:
    base_url = get_base_url(args.base_url)
    token = resolve_access_token()
    client = EvalGuardClient(base_url, access_token=token, timeout=args.timeout)
    if require_auth and not token:
        email, password = resolve_login_credentials(interactive=args.interactive)
        client.login(email, password)
    return client


def load_eval_config(path: str) -> EvaluationConfig:
    cfg_path = Path(path)
    if not cfg_path.exists():
        raise EvalGuardConfigError(f"Config file not found: {cfg_path}")
    try:
        raw = json.loads(cfg_path.read_text(encoding="utf-8"))
        return EvaluationConfig.model_validate(raw)
    except (ValueError, ValidationError) as exc:
        raise EvalGuardConfigError(f"Invalid evaluation configuration: {exc}") from exc


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="evalguard",
        description="EvalGuard AI CLI — evaluation, regression detection, and release gating.",
    )
    p.add_argument("--base-url", default=None, help="EvalGuard API base URL (or EVALGUARD_BASE_URL)")
    p.add_argument("--timeout", type=float, default=30.0, help="HTTP timeout in seconds")
    p.add_argument("--json", action="store_true", help="Emit machine-readable JSON output")
    p.add_argument("--interactive", action="store_true", help="Prompt for login credentials if env vars unset")

    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("health", help="Check backend health and readiness")

    proj = sub.add_parser("projects", help="Manage projects")
    proj_sub = proj.add_subparsers(dest="subcommand", required=True)
    proj_sub.add_parser("list", help="List accessible projects")

    tgt = sub.add_parser("targets", help="Inspect targets")
    tgt_sub = tgt.add_subparsers(dest="subcommand", required=True)
    tgt_list = tgt_sub.add_parser("list", help="List targets in a project")
    tgt_list.add_argument("--project-id", required=True)

    ds = sub.add_parser("datasets", help="Inspect datasets")
    ds_sub = ds.add_subparsers(dest="subcommand", required=True)
    ds_list = ds_sub.add_parser("list", help="List datasets in a project")
    ds_list.add_argument("--project-id", required=True)

    runs = sub.add_parser("runs", help="Manage evaluation runs")
    runs_sub = runs.add_subparsers(dest="subcommand", required=True)
    rc = runs_sub.add_parser("create", help="Create an evaluation run")
    rc.add_argument("--project-id", required=True)
    rc.add_argument("--target-version-id", required=True)
    rc.add_argument("--dataset-version-id", required=True)
    rc.add_argument("--evaluator-config-id", required=True)
    rc.add_argument("--mode", default="OFFLINE_FIXTURE")
    rc.add_argument("--idempotency-key", default=None)
    rg = runs_sub.add_parser("get", help="Get run status and summary")
    rg.add_argument("run_id")
    rw = runs_sub.add_parser("wait", help="Poll run until terminal status")
    rw.add_argument("run_id")
    rw.add_argument("--max-wait", type=float, default=120.0)
    rw.add_argument("--poll-interval", type=float, default=0.5)
    rx = runs_sub.add_parser("cancel", help="Request run cancellation")
    rx.add_argument("run_id")

    cmp_p = sub.add_parser("compare", help="Compare baseline and candidate runs")
    cmp_p.add_argument("--project-id", required=True)
    cmp_p.add_argument("--baseline-run-id", required=True)
    cmp_p.add_argument("--candidate-run-id", required=True)

    gate_p = sub.add_parser("gate", help="Evaluate a release gate for a comparison")
    gate_p.add_argument("--comparison-id", required=True)
    gate_p.add_argument("--release-policy-id", required=True)

    rep_p = sub.add_parser("report", help="Create and download a report")
    rep_p.add_argument("--comparison-id", required=True)
    rep_p.add_argument("--format", choices=["json", "html"], default="json")
    rep_p.add_argument("--release-decision-id", default=None)
    rep_p.add_argument("--output", default=None)
    rep_p.add_argument("--overwrite", action="store_true")

    ev_p = sub.add_parser("evaluate", help="Run declarative end-to-end evaluation & release gate")
    ev_p.add_argument("--config", required=True, help="Path to evaluation JSON configuration file")
    ev_p.add_argument("--overwrite", action="store_true", help="Allow overwriting existing report files")

    return p


def _cmd_evaluate(args: argparse.Namespace) -> int:
    cfg = load_eval_config(args.config)
    with _make_client(args, require_auth=True) as client:
        if cfg.baseline_run_id:
            baseline_run = client.wait_for_run(
                cfg.baseline_run_id,
                poll_interval_seconds=cfg.poll_interval_seconds,
                timeout_seconds=cfg.timeout_seconds,
            )
        else:
            if not cfg.baseline_target_version_id:
                raise EvalGuardConfigError(
                    "Either baseline_run_id or baseline_target_version_id must be provided."
                )
            b_created = client.create_run(
                cfg.project_id,
                target_version_id=cfg.baseline_target_version_id,
                dataset_version_id=cfg.dataset_version_id,
                evaluator_config_id=cfg.evaluator_config_id,
                mode=cfg.mode,
                max_cases=cfg.max_cases,
                budget=cfg.baseline_budget,
                idempotency_key=cfg.baseline_idempotency_key,
            )
            baseline_run = client.wait_for_run(
                b_created["id"],
                poll_interval_seconds=cfg.poll_interval_seconds,
                timeout_seconds=cfg.timeout_seconds,
            )

        c_created = client.create_run(
            cfg.project_id,
            target_version_id=cfg.candidate_target_version_id,
            dataset_version_id=cfg.dataset_version_id,
            evaluator_config_id=cfg.evaluator_config_id,
            mode=cfg.mode,
            max_cases=cfg.max_cases,
            budget=cfg.candidate_budget,
            idempotency_key=cfg.candidate_idempotency_key,
        )
        candidate_run = client.wait_for_run(
            c_created["id"],
            poll_interval_seconds=cfg.poll_interval_seconds,
            timeout_seconds=cfg.timeout_seconds,
        )

        comparison = client.compare_runs(
            cfg.project_id,
            baseline_run_id=baseline_run["id"],
            candidate_run_id=candidate_run["id"],
        )
        cases_page = client.list_comparison_cases(comparison["id"], page=1, page_size=100)
        comp_cases = list(cases_page.get("items") or [])
        decision = client.evaluate_release_gate(
            comparison["id"], release_policy_id=cfg.release_policy_id
        )
        exit_code = recommendation_to_exit_code(decision.get("recommendation"))

        report_data = build_json_report(
            project_id=cfg.project_id,
            baseline_run=baseline_run,
            candidate_run=candidate_run,
            comparison=comparison,
            comparison_cases=comp_cases,
            decision=decision,
            exit_code=exit_code,
        )
        out_dir = Path(cfg.report_dir)
        written: list[str] = []
        if "json" in cfg.report_formats:
            p = safe_write_file(
                out_dir / "evalguard-report.json",
                json.dumps(report_data, indent=2),
                overwrite=args.overwrite,
            )
            written.append(str(p))
        if "junit" in cfg.report_formats:
            p = safe_write_file(
                out_dir / "evalguard-junit.xml",
                render_junit_xml(report_data),
                overwrite=args.overwrite,
            )
            written.append(str(p))
        if "html" in cfg.report_formats:
            rep = client.create_report(
                comparison["id"],
                fmt="html",
                release_decision_id=decision["id"],
            )
            body, _, _ = client.download_report(rep["id"])
            p = safe_write_file(
                out_dir / "evalguard-report.html",
                body,
                overwrite=args.overwrite,
            )
            written.append(str(p))

        result = {
            "recommendation": decision.get("recommendation"),
            "exit_code": exit_code,
            "comparison_id": comparison.get("id"),
            "release_decision_id": decision.get("id"),
            "baseline_run_id": baseline_run.get("id"),
            "candidate_run_id": candidate_run.get("id"),
            "reports": written,
            "human_sign_off_status": decision.get("sign_off_status"),
        }
        _print(result, as_json=args.json)
        return exit_code


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "health":
            with _make_client(args, require_auth=False) as client:
                data = {"health": client.health(), "ready": client.ready()}
            _print(data, as_json=args.json)
            sys.exit(EXIT_OK)

        if args.command == "evaluate":
            sys.exit(_cmd_evaluate(args))

        with _make_client(args, require_auth=True) as client:
            if args.command == "projects" and args.subcommand == "list":
                _print(client.list_projects(), as_json=args.json)
            elif args.command == "targets" and args.subcommand == "list":
                _print(client.list_targets(args.project_id), as_json=args.json)
            elif args.command == "datasets" and args.subcommand == "list":
                _print(client.list_datasets(args.project_id), as_json=args.json)
            elif args.command == "runs":
                if args.subcommand == "create":
                    _print(
                        client.create_run(
                            args.project_id,
                            target_version_id=args.target_version_id,
                            dataset_version_id=args.dataset_version_id,
                            evaluator_config_id=args.evaluator_config_id,
                            mode=args.mode,
                            idempotency_key=args.idempotency_key,
                        ),
                        as_json=args.json,
                    )
                elif args.subcommand == "get":
                    _print(client.get_run(args.run_id), as_json=args.json)
                elif args.subcommand == "wait":
                    _print(
                        client.wait_for_run(
                            args.run_id,
                            poll_interval_seconds=args.poll_interval,
                            timeout_seconds=args.max_wait,
                        ),
                        as_json=args.json,
                    )
                elif args.subcommand == "cancel":
                    _print(client.cancel_run(args.run_id), as_json=args.json)
            elif args.command == "compare":
                _print(
                    client.compare_runs(
                        args.project_id,
                        baseline_run_id=args.baseline_run_id,
                        candidate_run_id=args.candidate_run_id,
                    ),
                    as_json=args.json,
                )
            elif args.command == "gate":
                decision = client.evaluate_release_gate(
                    args.comparison_id, release_policy_id=args.release_policy_id
                )
                _print(decision, as_json=args.json)
                sys.exit(recommendation_to_exit_code(decision.get("recommendation")))
            elif args.command == "report":
                rep = client.create_report(
                    args.comparison_id,
                    fmt=args.format,
                    release_decision_id=args.release_decision_id,
                )
                if args.output:
                    body, _, _ = client.download_report(rep["id"])
                    safe_write_file(Path(args.output), body, overwrite=args.overwrite)
                _print(rep, as_json=args.json)
        sys.exit(EXIT_OK)
    except KeyboardInterrupt:
        print("Interrupted by user.", file=sys.stderr)
        sys.exit(EXIT_ERROR)
    except (EvalGuardConfigError, EvalGuardAuthError, EvalGuardTimeoutError, EvalGuardAPIError, EvalGuardError, FileExistsError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(EXIT_ERROR)


if __name__ == "__main__":
    main()
