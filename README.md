# EvalGuard AI

**AI Reliability Engineering, Agent Evaluation, and Release Governance Platform**

> **Current Status: Phase 1 — Backend Foundation, Authentication, Project Management, and Frontend Application Shell.**
> Phase 0 is complete and verified. Phase 1 implements FastAPI, Pydantic Settings, SQLAlchemy 2.x + Alembic migrations on MySQL 8, Argon2id + JWT authentication with rotating HttpOnly refresh cookies, project management with RBAC and sanitized audit events, and the React + TypeScript + Vite frontend shell. Evaluation engine, datasets, LangGraph workers, FinSight AI, and Refund Agent integrations remain planned for later phases.

---

## Project Objective

EvalGuard AI is a local-first, portfolio-oriented platform designed to help engineering teams evaluate AI applications, detect hallucinations and regressions, validate agent tool behavior, enforce business policies, identify evidence-backed failure causes, and support human-controlled release decisions.

## Real-World Problem Statement

LLM-powered applications and tool-using agents fail in ways traditional unit tests rarely catch:

- Silent quality regressions after prompt, model, or retrieval changes.
- Numerically incorrect or unsupported claims presented confidently.
- Agents executing sensitive actions without required tool calls or human approvals.
- Policy violations hidden inside multi-step execution traces.
- Lack of reproducible evidence tying a release decision back to specific failing cases.

Teams need a structured, repeatable evaluation and governance workflow rather than ad-hoc manual spot checks.

## Intended Users

- **AI / ML Engineers** validating prompts, models, retrieval pipelines, and agent graphs before release.
- **Backend & Platform Engineers** checking tool-call contracts, timeouts, and policy enforcement.
- **QA & Reliability Engineers** triaging regressions and inspecting evidence-backed failure causes.
- **Product / Release Approvers** reviewing evaluation summaries and making human-controlled release decisions.

## Planned Solution

EvalGuard AI will combine:

1. **Target & Dataset Management** — Register authorized application targets and versioned dev/holdout evaluation datasets.
2. **Deterministic Evaluation First** — Objective checks (numerical accuracy, schema validation, required approval events, policy rules) before optional LLM-based evaluation.
3. **Orchestrated Execution & Observability** — A durable MySQL-backed worker executing runs with LangGraph orchestration and SQLite checkpointing.
4. **Regression Intelligence** — Run-to-run comparisons surfacing newly failing, recovered, and flaky cases.
5. **Policy & Mutation Testing** — Business policy enforcement and consistency/mutation checks to uncover brittle behavior.
6. **Human-Controlled Release Governance** — Evidence-backed summaries where critical deterministic failures cannot be overridden by an LLM judge.

## System Architecture Overview (Planned)

See [docs/architecture/system-overview.md](docs/architecture/system-overview.md) for the full architectural blueprint. At a high level:

- **Frontend (React + TypeScript + Vite + Tailwind + Recharts)** communicates with the backend over REST and Server-Sent Events (SSE).
- **Backend (FastAPI + SQLAlchemy 2.x + Alembic + Pydantic)** maintains strict separation between API routes, services, repositories, adapters, evaluators, policies, mutations, and LangGraph workflows.
- **MySQL 8** is the authoritative business-state database (users, targets, datasets, runs, results, policies, release decisions, durable job queue).
- **SQLite** is used exclusively for LangGraph checkpointing.
- **Target Adapters** isolate external applications (FinSight AI and the Simulated Refund Agent) behind a consistent contract and treat all target responses and traces as untrusted data.

## Proposed Technology Stack

- **Backend:** Python 3.12 (preferred), FastAPI, SQLAlchemy 2.x, Alembic, Pydantic
- **Database:** MySQL 8 (authoritative state), SQLite (LangGraph checkpointing only)
- **Agent Orchestration & Models:** LangGraph, LangChain Core, Groq (optional), Gemini (optional)
- **Frontend:** React, TypeScript, Vite, Tailwind CSS, Recharts
- **Security & Auth:** JWT authentication, Argon2 password hashing
- **Execution & Streaming:** Durable MySQL-backed worker, Server-Sent Events (SSE)
- **Testing & CI:** Pytest, Vitest, Playwright, GitHub Actions

*Note: None of these packages are installed or wired up in Phase 0. No AWS/S3, PostgreSQL, Redis, Docker, Kubernetes, or GPU hardware is required.*

## Planned Primary Integrations

1. **FinSight AI (Phase 6):** An existing financial research application built with FastAPI, LangGraph, hybrid RAG, MySQL, and React. Integration will be read-only and disabled by default (`ENABLE_FINSIGHT_LIVE=false`).
2. **Simulated Returns and Refunds Agent (Phase 7):** A small, self-contained action-based agent operating strictly on mock orders, fictional refund policies, explicit human approval events, and simulated transactions. No real customer data or real payment processing will ever be used.

## Local Development Requirements

- **OS:** Windows, macOS, or Linux (CPU-only development laptop supported)
- **Python:** 3.12 preferred
- **Node.js & npm:** LTS / Node 20+ recommended for future frontend phases
- **MySQL:** MySQL Server 8.0+ (required starting in Phase 1)
- **Git:** 2.x

No paid API keys are required for Phase 0. Live evaluation and live target integrations are disabled by default in `.env.example`.

## Development Phase Roadmap

Detailed descriptions are maintained in [docs/implementation-roadmap.md](docs/implementation-roadmap.md).

| Phase | Name | Status |
| :---: | --- | --- |
| 0 | Project initialization | Complete |
| 1 | Backend foundation and authentication | Complete (Local Acceptance Passed) |
| 2 | Target and dataset management | Complete (Local Acceptance Passed) |
| 3 | Deterministic evaluation engine | Complete (Local Acceptance Passed) |
| 4 | LangGraph execution and observability | Complete (Local Acceptance Passed) |
| 5 | Regression intelligence | Complete (Local Acceptance Passed) |
| 6 | FinSight AI integration | Complete (Replay Passed; Live Disabled) |
| 7 | Refund Agent and business policies | Complete (Local Acceptance Passed) |
| 8 | Mutation and consistency testing | Complete (Hardened & Verified) |
| 9 | Advanced AI evaluation | Complete (Offline Passed; Live Disabled) |
| 10 | Live providers and analytics | Complete (Hardened; Live Disabled) |
| 11 | SDK, CLI and CI/CD | Complete (Local Passed; Hosted CI Pending) |
| 12 | Final frontend integration | Complete (Local UI Verified) |
| 13 | Testing and final release | Complete (**LOCAL RELEASE VERIFIED**) |

## Final Phase 13 Documentation

- [Final Verification Report](docs/final-verification-report.md)
- [Final Benchmark Report](docs/evaluation/final-benchmark-report.md)
- [Final Security Audit](docs/security/final-security-audit.md)
- [Local Performance Benchmarks](docs/performance/local-benchmarks.md)
- [Recruiter Demo Guide](docs/demo/recruiter-demo-guide.md)
- [Local Release Checklist](docs/release/local-release-checklist.md)
- [Phase 11 SDK/CLI/CI Guide](docs/api/phase11-sdk-cli-ci.md)
- [Phase 12 Design System](docs/frontend/design-system.md)

## Local Startup & Verification Commands (Phase 1)

```powershell
# Apply Alembic migrations (from backend/)
cd backend
..\.venv\Scripts\alembic.exe upgrade head

# Start FastAPI backend
..\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000 --reload

# Run backend tests & lint
..\.venv\Scripts\pytest.exe -v
..\.venv\Scripts\ruff.exe check app tests

# Start frontend dev server (from frontend/)
cd ..\frontend
npm run dev

# Run frontend tests, typecheck, lint & build
npm test
npm run typecheck
npm run lint
npm run build
```

See [docs/api/phase1-api.md](docs/api/phase1-api.md) for API endpoints and the project permission matrix.

## Current Implementation Status

- **Implemented in Phases 0 & 1:**
  - Repository folder structure, Git init, `.env.example`, `.gitignore`, `AGENTS.md`, and docs
  - Three synthetic starter JSON fixtures under `evaluation/fixtures/`
  - FastAPI backend (`backend/app/main.py`) with lifespan, CORS, request ID/duration middleware, structured JSON logging, and centralized safe error handling
  - Five MySQL 8 models via Alembic migration `0001_phase1_initial`: `users`, `refresh_tokens`, `projects`, `project_members`, `audit_events`
  - Argon2id password hashing, short-lived JWT access tokens, rotating HttpOnly refresh cookies with family revocation on replay, bounded in-memory login rate limiting
  - Project CRUD, soft archival, membership management, `OWNER`/`DEVELOPER`/`REVIEWER` RBAC, last-owner protection
  - React + TypeScript + Vite frontend shell (`#10243C` navy, `#087F80` teal, light/dark themes) with single-flight refresh coordination
- **Not Yet Implemented:**
  - Targets, datasets, evaluation engine, policy engine, LangGraph workflow, and durable worker
  - FinSight AI and Refund Agent integrations
  - SDK, CLI, and CI/CD pipelines

No benchmark results, customer usage, production readiness, or security certifications are claimed.
