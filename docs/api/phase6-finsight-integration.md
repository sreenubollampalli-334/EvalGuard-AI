# Phase 6 — FinSight AI Integration

## Scope & Repository Separation

- **Independent repository (READ-ONLY):** `C:\Users\sreen\FinSight-AI`
- **No modifications** were made to FinSight AI during Phase 6.
- Integration uses verified FinSight API contracts and sanitized captured benchmark artifacts.

## Verified FinSight AI Contract

- Application version: `0.1.0`
- Authentication: `POST /api/auth/login` (`access_token` + `finsight_refresh` cookie)
- Asynchronous research jobs:
  - `POST /api/research` (`202 Accepted`)
  - `GET /api/research/{research_id}`
  - `GET /api/research/{research_id}/events`
  - `GET /api/research/{research_id}/stream`
  - `POST /api/research/{research_id}/cancel`
  - `GET /api/reports/{research_id}`
- Financial REST endpoints: `GET /api/financial/{ticker}/metrics`, `/ratios`, `/trends`, `POST /api/financial/compare`
- Financial LangChain tools: `get_financial_metric`, `compare_companies`, `get_financial_trend`, `calculate_<metric>`

## Execution Modes

| Mode | Description | Network / Provider Calls | Default |
| --- | --- | --- | --- |
| `OFFLINE_FIXTURE` | EvalGuard deterministic offline fixture adapter | None | Enabled |
| `FINSIGHT_REPLAY` | Offline replay of sanitized captured FinSight evidence artifacts | None | Enabled |
| `FINSIGHT_LIVE_LOCAL` | Loopback-only HTTP adapter against an authorized running local FinSight backend | Loopback HTTP (`127.0.0.1`, `localhost`, `::1` only) | **Disabled** (`ENABLE_FINSIGHT_LIVE=false`) |

Mixed-mode comparisons (e.g., `FINSIGHT_REPLAY` vs `FINSIGHT_LIVE_LOCAL` or `OFFLINE_FIXTURE`) are deterministically rejected with `400 incompatible_mode`.

## Security & Authorization Controls

- `ENABLE_FINSIGHT_LIVE=false` by default; server-side enforcement in both `EvaluationRunService` and `FinSightLiveLocalAdapter`.
- `validate_loopback_base_url()` permits only `http`/`https` loopback hosts (`127.0.0.1`, `localhost`, `::1`) with no embedded credentials.
- HTTP redirects (`301/302/303/307/308`) are disabled and reported as `redirect_rejected`.
- `POST /api/research` is dispatched **once**; uncertain completion or polling exhaustion returns `timeout` (`unknown_completion_max_polls` / `unknown_completion_timeout`) without automatic retry.
- `FINSIGHT_ACCESS_TOKEN` is loaded from ignored `.env` only and never persisted in `budget_json`, `target_versions`, checkpoints, logs, reports, or browser storage.
- `resolve_finsight_replay_file()` whitelists explicit replay keys and rejects path traversal.

## Dataset & Replay Artifacts

- **Development dataset (12 real FY2026 cases):** `evaluation/datasets/dev/phase6_finsight_dev.jsonl`
  - AAPL (`0000320193-26-000026`, `period_end=2026-09-26`): revenue, net income, gross profit, operating income, total assets, net profit margin (`27.6035%`).
  - MSFT (`0001193125-26-323660`, `period_end=2026-06-30`): revenue, net income, gross profit, operating income, net profit margin (`40.3054%`).
  - Citation validity case (`FSA-001-CITE`).
- **Captured baseline replay artifact:** `evaluation/fixtures/finsight_replay_baseline_v1.json` (`deliberately_modified_mutation: false`, git revision `1796afd5e6ef9942b09bc6ac3c3899287996a070`, model `openai/gpt-oss-120b`, `usage: null`).
- **Deliberately modified defective replay variant:** `evaluation/fixtures/finsight_replay_defective_v2.json` (`deliberately_modified_mutation: true`; mutates `FSA-001` value, `FSA-002` period to `FY2025`, and `FSA-001-CITE` accession + clears `tool_events`).

## Financial Tool Argument Assertions

`RequiredToolEvaluator` validates optional `required_tool_args` (`ticker`, `metric`, `fiscal_year`, `fiscal_period`, `quarter`) against observable `ToolEvent.sanitized_args` (never trusting free-text claims). Missing or mismatched arguments fail deterministically.

## Honest Verification Scope

- **Offline replay acceptance (`FINSIGHT_REPLAY`)** is verified end-to-end (unit, worker, API, governance `NO_GO` gating, and real browser E2E).
- **Live local FinSight integration (`FINSIGHT_LIVE_LOCAL`)** is implemented, loopback-gated, and verified via mocked `httpx.MockTransport` tests, **not** smoke-tested against a live running FinSight server because `ENABLE_FINSIGHT_LIVE=false` by default and no live LLM provider credentials are used during Phase 6 acceptance.
