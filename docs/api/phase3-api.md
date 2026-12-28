# EvalGuard AI — Phase 3 API Reference

All routes are mounted under `/api/v1`. Project membership is enforced on every nested execution resource (`404` for non-members).

## Evaluation Run Endpoints

| Method | Path | Allowed Roles | Status | Description |
| --- | --- | --- | :---: | --- |
| `POST` | `/projects/{project_id}/runs` | `OWNER`, `DEVELOPER` | `202` | Queue an `OFFLINE_FIXTURE` evaluation run atomically (`run`, `run_job`, `case_runs`, `run_events`). Supports `idempotency_key` (`409` on fingerprint mismatch). Rejects non-`FIXTURE` targets. |
| `GET` | `/projects/{project_id}/runs` | Any member | `200` | Paginated run history with summary metrics |
| `GET` | `/runs/{run_id}` | Any member | `200` | Run status, pinned hashes, and summary metrics (`null` when undefined) |
| `GET` | `/runs/{run_id}/cases` | Any member | `200` | Paginated case runs (filterable by `?status=`) |
| `GET` | `/case-runs/{case_run_id}` | Any member | `200` | Case input, expectation, latest attempt output/trace, and assertions |
| `GET` | `/case-runs/{case_run_id}/assertions` | Any member | `200` | Per-assertion verdicts and evidence |
| `GET` | `/runs/{run_id}/events` | Any member | `200` | Monotonically ordered polling events (`after_id`, `limit`) |
| `POST` | `/runs/{run_id}/cancel` | `OWNER`, `DEVELOPER` | `200` | Cancel queued run immediately or request cancellation of running run |

## Deterministic Evaluator Rules

| `rule_type` | Description |
| --- | --- |
| `exact_match` | Strict JSON type preservation with optional case/whitespace normalization |
| `numeric_tolerance` | Python `Decimal`; `max(abs_tol, abs(expected) * rel_tol)`; rejects `NaN`/`Infinity`/booleans/unit or period mismatch |
| `json_schema` | Draft 2020-12 validation with remote `$ref` retrieval disabled |
| `citation_identifiers` | Presence/required/allowed citation ID check (not semantic claim grounding) |
| `required_tool` | Required tool invocation and allowed-tool list check on observable trace |
| `event_sequence` | Ordering and matching approval-before-action reference check |
| `duplicate_mock_action` | Caps simulated action count per case trace |
| `qualitative_rubric` | Returns `REVIEW_REQUIRED` in Phase 3 (deferred to Phase 9) |

## Worker Startup Command

```powershell
cd backend
..\.venv\Scripts\python.exe -m app.worker
```
