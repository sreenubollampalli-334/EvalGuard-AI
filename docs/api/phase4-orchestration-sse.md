# EvalGuard AI — Phase 4 LangGraph Orchestration & SSE Streaming

## Responsibility Boundary

- **MySQL 8 (Authoritative):** Job claiming (`run_jobs`), worker lease & heartbeat fencing, attempts, terminal case statuses, assertions, and persisted `run_events`.
- **LangGraph + SQLite Checkpointer (`storage/checkpoints/langgraph.sqlite`):** Per-case 7-node workflow orchestration holding ONLY minimal IDs, references, stage metadata, and execution flags. No credentials, tokens, or full target responses are checkpointed.
- **Thread ID Mapping:** `run:{run_id}:case:{case_run_id}:attempt:{attempt_id}`

## Graph Nodes & Conditional Edges

1. `prepare_case` — Checks cancellation and budget. Routes to `finalize_case` when cancelled/budget-exhausted, else `execute_target`.
2. `execute_target` — Runs approved offline `FixtureAdapter`. Routes to `classify_error` when `target_status != "ok"`, else `normalize_result`.
3. `classify_error` — Records explicit `error_code`, sets `retry_permitted = False` (no silent retry of uncertain effects), proceeds to `normalize_result`.
4. `normalize_result` — Defensively re-validates `NormalizedResult` and checks mid-case cancellation.
5. `evaluate_deterministic` — Reuses the server-controlled Phase 3 evaluator registry and emits `ASSERTION_COMPLETED`.
6. `aggregate_assertions` — Computes case verdict (`FAILED` > `REVIEW_REQUIRED` > `PASSED`).
7. `finalize_case` — Terminal node before worker performs lease-fenced transactional commit to MySQL.

## Authenticated SSE Protocol

- **Endpoint:** `GET /api/v1/runs/{run_id}/stream`
- **Authentication:** `Authorization: Bearer <access_token>` header via fetch-based streaming client (never tokens in URLs or query parameters).
- **Resume Cursor:** `Last-Event-ID` header or `?after_id=` query parameter.
- **Frames:** `run_event` (persisted MySQL row), `heartbeat` (keepalive when idle), `terminal` (sent once run reaches `COMPLETED`, `FAILED`, or `CANCELLED`, then stream closes).
- **Connection hygiene:** Opens a short-lived DB session per poll and releases it immediately before sleeping.
- **Fallback:** Frontend falls back to polling if SSE encounters repeated failures.

## Worker Health Endpoint

- `GET /api/v1/runs/{run_id}/worker-health` — Returns `worker_state` (`idle`, `running`, `stale`, `completed`, `unavailable`), `last_heartbeat`, `active_stage`, and case counters.
