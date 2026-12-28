# Phase 11 — Python SDK, CLI, Reports & Offline CI/CD

## Package Location

- `sdk/` (`evalguard-sdk` v0.1.0, editable install via `pip install -e sdk`).
- Pure HTTP client (`httpx` + `pydantic`); zero direct backend DB or service imports.

## Supported SDK Methods (`EvalGuardClient`)

- Health & Auth: `health()`, `ready()`, `login(email, password)`
- Registry & Datasets: `list_projects()`, `create_target()`, `list_targets()`, `create_target_version()`, `create_dataset()`, `list_datasets()`, `import_dataset_snapshot()`, `create_evaluator_config()`
- Runs & Evidence: `create_run()`, `get_run()`, `list_run_cases()`, `list_case_assertions()`, `list_run_events()`, `cancel_run()`, `wait_for_run()`
- Governance & Reports: `compare_runs()`, `list_comparison_cases()`, `create_release_policy()`, `evaluate_release_gate()`, `create_report()`, `get_report()`, `download_report()`

## CLI Exit Code Contract (`evalguard`)

| Code | Meaning |
| --- | --- |
| `0` | Release gate `ELIGIBLE` (automated eligibility only; **not** human release approval) or utility command success. |
| `1` | Release gate `NO_GO` (regression, critical failure, or unmet mandatory criteria). |
| `2` | `REVIEW_NEEDED` or incomplete required evidence. |
| `3` | Configuration, authentication, connection, timeout, or execution error. |

## Authentication & Security

- Credentials are supplied via `EVALGUARD_ACCESS_TOKEN`, or `EVALGUARD_EMAIL` + `EVALGUARD_PASSWORD`, or `--interactive` prompt.
- Passwords and tokens are never passed as CLI arguments and never logged.
- Non-idempotent `POST` requests are never auto-retried on errors; `wait_for_run()` never creates a second run on timeout.

## GitHub Actions Workflow

- `.github/workflows/evalguard-ci.yml`: least-privilege (`contents: read`), isolated MySQL 8 service, synthetic CI-only secrets, all live flags disabled (`ENABLE_LIVE_EVAL=false`, `ENABLE_LIVE_JUDGE=false`, `ENABLE_FINSIGHT_LIVE=false`), Alembic upgrade, backend suite, SDK/CLI suite, and frontend checks/build.
- No `pull_request_target`, no external API keys required, and branch protection is **not** enabled automatically.
