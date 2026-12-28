# AGENTS.md — Coding Rules for EvalGuard AI

This file defines mandatory rules for all AI coding agents and human contributors working in the **EvalGuard AI** repository.

## Core Governance Rules

1. **Follow the phase-by-phase roadmap.** Work strictly within the sequence defined in `docs/implementation-roadmap.md` (Phases 0 through 13).
2. **Never implement future phases without approval.** Do not scaffold or implement code belonging to later phases unless the user explicitly approves advancing.
3. **Preserve existing working functionality.** Do not break verified behavior when adding features or fixing bugs.
4. **Inspect existing files before modifying them.** Always read the current file contents and directory layout before making changes.
5. **Maintain separation of responsibilities.** Keep clear boundaries between:
   - `api/` — HTTP/SSE routes, request parsing, status codes
   - `services/` — business logic and orchestration
   - `repositories/` — database persistence queries
   - `adapters/` — external target application integrations
   - `evaluators/` — deterministic and AI-based evaluation logic
   - `policies/` — business policy rules and enforcement
   - `mutations/` — input mutation and consistency generators
   - `graph/` — LangGraph workflow definitions
   - `models/` — SQLAlchemy ORM models
   - `schemas/` — Pydantic request/response and domain schemas
6. **Use type hints and structured schemas.** All new Python functions and methods must include type hints. Use Pydantic schemas for API boundaries, configuration, and structured evaluation artifacts.
7. **Prefer deterministic evaluation for objective checks.** Use deterministic code for calculations, schema checks, required tool/approval events, regex/exact matches, and policy assertions.
8. **Never allow an LLM judge to override a critical failure.** A critical deterministic or policy failure always fails the case and gates release decisions regardless of any LLM judge score.
9. **Store credentials only in ignored environment files.** Never hardcode secrets, API keys, tokens, or database passwords in source code, fixtures, docs, or committed config files. Use `.env` (git-ignored) and keep `.env.example` sanitized with blank secret placeholders.
10. **Use only authorized targets and simulated data.** Never use real customer data, personal financial records, or real payment transactions. Target only explicitly authorized local or test endpoints.
11. **Write tests for new functionality.** Every implemented phase must include appropriate automated tests (e.g., Pytest, Vitest, Playwright as introduced).
12. **Report actual test results.** Never fabricate test runs, pass rates, benchmark scores, database connectivity, or evaluation metrics. Clearly report skipped, failed, or pending checks.
13. **Do not modify or remove user files unnecessarily.** Keep changes minimal and scoped to the requested task.
14. **Keep documentation synchronized with implementation.** Update `README.md` and relevant `docs/` files whenever architecture, configuration, or phase status changes.
15. **Use MySQL as the authoritative business-state database.** Store all durable application state (users, targets, datasets, runs, results, policies, release decisions, jobs) in MySQL 8. Use SQLite strictly for LangGraph checkpointing.
16. **Treat application responses and traces as untrusted data.** Never execute code from target outputs, never interpolate untrusted target text into SQL or shell commands, and sanitize outputs before display or logging.
17. **Do not push commits or deploy without approval.** Never run `git push`, publish packages, or deploy services unless explicitly instructed by the user.
18. **Stop after completing the requested phase.** Summarize what was done, list actual verification results and pending items, and wait for explicit approval before starting the next phase.

## Additional Local-First Constraints

- Must run on a CPU-based development laptop with no GPU dependency.
- No AWS/S3, PostgreSQL, Redis, Kubernetes, or mandatory Docker requirement initially.
- Do not add empty stub implementation modules (e.g., empty `.py`/`.ts` files) that falsely imply completed functionality.
- Keep live evaluation (`ENABLE_LIVE_EVAL`) and live FinSight integration (`ENABLE_FINSIGHT_LIVE`) disabled by default.
