# Phase 10 — Live LLM Provider Integration, Pricing, Budget & Analytics

## Database Schema (Alembic `0008_phase10_live_analytics`, 34 app tables)
- `model_rate_cards` — Versioned provider/model pricing (`input_price_per_million`, `output_price_per_million`, nullable when unknown, `pricing_source`, `verified_on`, `effective_version`).
- `usage_records` — Target and judge token accounting (`input_tokens`, `output_tokens`, `total_tokens`, `latency_ms`, `estimated_cost_usd`, `cost_status`: `ESTIMATED | UNKNOWN_PRICING | MISSING_USAGE`, `provider_request_id`).

## Adapters & Safety Defaults
- `GroqTargetAdapter` (`backend/app/adapters/llm_provider.py`): OpenAI-compatible Groq chat completions adapter, single-dispatch (no blind retry of uncertain timeouts), strictly gated by `ENABLE_LIVE_EVAL=false` by default.
- `GroqLiveJudgeAdapter`: strictly gated by `ENABLE_LIVE_JUDGE=false` by default.
- Never fabricates missing usage (`None`) as `0`, never invents pricing, never logs API keys.

## API Endpoints (`/api/v1`)
- `GET /projects/{project_id}/analytics/status` (safe booleans only — never returns credentials)
- `POST/GET /projects/{project_id}/rate-cards`
- `POST /projects/{project_id}/budget-preview`
- `GET /projects/{project_id}/analytics/usage`
