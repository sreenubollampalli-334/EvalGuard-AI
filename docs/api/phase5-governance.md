# EvalGuard AI — Phase 5 Regression Intelligence & Release Governance

## New Tables (`0004_phase5_governance`)

- `comparisons` — Immutable paired-case comparison header (`baseline_run_id`, `candidate_run_id`, `algorithm_version`, `immutable_summary_json`)
- `comparison_results` — Per-case paired result, classification, criticality, assertion diffs, and failure attribution
- `release_policies` — Immutable versioned declarative release thresholds (mandatory critical gates cannot be disabled)
- `reviews` — Append-only human review records with optimistic concurrency (`expected_review_version`)
- `release_decisions` — Gate recommendations (`ELIGIBLE`, `REVIEW_NEEDED`, `NO_GO`) separate from sign-off (`NOT_APPROVED`, `APPROVED`, `REJECTED`)
- `reports` — Immutable redacted JSON / escaped HTML comparison reports with SHA-256 `content_hash`

## Regression Classification Matrix

| Baseline | Candidate | Classification |
| --- | --- | --- |
| `PASSED` | `FAILED` | `REGRESSION` |
| `FAILED` | `PASSED` | `IMPROVEMENT` |
| `PASSED` | `PASSED` | `UNCHANGED_PASS` |
| `FAILED` | `FAILED` | `UNCHANGED_FAIL` |
| `PASSED`/`FAILED` | Unresolved | `COVERAGE_REGRESSION` |
| Unresolved | `PASSED`/`FAILED` | `COVERAGE_RECOVERY` |
| Unresolved | Unresolved | `UNCHANGED_UNRESOLVED` |
| Missing | Present / Missing | `UNMATCHED` |

## Release Gate & Authorization Rules

- **Non-overridable `NO_GO`:** Any critical candidate assertion failure, missing critical evidence, incompatible/unmatched scope, unmet minimum coverage, exceeded regressions, or unmet minimum decided pass rate produces `NO_GO`. Attempting to `APPROVED` sign-off a `NO_GO` decision returns `409 cannot_override_no_go`.
- **Role separation:** `OWNER` manages policies; `OWNER`/`DEVELOPER` create comparisons, evaluate gates, and generate reports; `OWNER`/`REVIEWER` submit reviews and sign-offs (`DEVELOPER` sign-off returns `403`).

## API Endpoints (`/api/v1`)

- `POST/GET /projects/{project_id}/comparisons`, `GET /comparisons/{comparison_id}`, `GET /comparisons/{comparison_id}/cases`
- `POST/GET /projects/{project_id}/release-policies`, `GET /release-policies/{policy_id}`
- `POST/GET /case-runs/{case_run_id}/reviews`
- `POST/GET /comparisons/{comparison_id}/release-decisions`, `POST /release-decisions/{decision_id}/sign-off`
- `POST /comparisons/{comparison_id}/reports`, `GET /reports/{report_id}`, `GET /reports/{report_id}/download`
