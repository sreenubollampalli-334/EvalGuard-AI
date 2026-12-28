# EvalGuard AI — System Overview (Planned Architecture)

> **Status:** Phase 1 backend foundation, authentication, project management, and frontend shell are implemented. Evaluation engine, LangGraph workers, FinSight AI, and Refund Agent integrations remain planned for Phases 2–13.

## 1. Purpose

EvalGuard AI is a local-first reliability engineering, agent evaluation, and release governance platform. It evaluates authorized AI applications, detects numerical/factual errors and regressions, verifies agent tool calls and business policies, and surfaces evidence-backed findings for human-controlled release decisions.

## 2. High-Level Component Architecture

```mermaid
flowchart LR
    UI["Frontend (React + TS + Vite + Tailwind + Recharts)"]
    API["FastAPI Backend (REST + SSE)"]
    SVC["Services Layer"]
    REPO["Repositories (SQLAlchemy 2.x)"]
    MYSQL[("MySQL 8 (Authoritative State)")]
    WORKER["Durable MySQL-Backed Worker"]
    GRAPH["LangGraph Orchestrator"]
    CKPT[("SQLite (Checkpointing Only)")]
    EVAL["Evaluators & Policies"]
    ADAPT["Target Adapters"]
    FS["FinSight AI (Phase 6)"]
    RA["Simulated Refund Agent (Phase 7)"]

    UI <-->|REST / SSE| API
    API --> SVC
    SVC --> REPO
    REPO <--> MYSQL
    WORKER <--> MYSQL
    WORKER --> GRAPH
    GRAPH <--> CKPT
    GRAPH --> ADAPT
    GRAPH --> EVAL
    ADAPT -.-> FS
    ADAPT -.-> RA
```

## 3. Architectural Layers (Backend)

| Layer | Directory | Responsibility |
| --- | --- | --- |
| API | `backend/app/api/` | HTTP & SSE endpoints, auth dependencies, request/response serialization |
| Core | `backend/app/core/` | Settings loading, JWT/Argon2 security helpers, logging, error types |
| Database | `backend/app/database/` | SQLAlchemy 2.x engine, session management, base metadata |
| Models | `backend/app/models/` | ORM entities persisted in MySQL 8 |
| Schemas | `backend/app/schemas/` | Pydantic validation schemas for API and internal contracts |
| Repositories | `backend/app/repositories/` | Encapsulated data-access queries |
| Services | `backend/app/services/` | Domain workflows, release gating, run orchestration |
| Adapters | `backend/app/adapters/` | Standardized interfaces to external target apps (FinSight, Refund Agent, mocks) |
| Evaluators | `backend/app/evaluators/` | Deterministic checks first, optional LLM-as-a-judge evaluators second |
| Policies | `backend/app/policies/` | Declarative/code-enforced business and safety rules |
| Mutations | `backend/app/mutations/` | Controlled input perturbations for consistency testing |
| Graph | `backend/app/graph/` | LangGraph state machine for durable multi-step evaluation runs |

## 4. Storage Responsibilities

- **MySQL 8 (Authoritative Business State):** Users, roles, targets, datasets, dataset cases, evaluation runs, case results, evaluator scores, policy violations, regression reports, release decisions, audit logs, and durable job queue records.
- **SQLite (Checkpointing Only):** LangGraph execution checkpoints (`CHECKPOINT_PATH`) for resuming interrupted local graph executions. It is never used as the primary business database.
- **Local Filesystem (`storage/`):** Generated run artifacts, exported JSON/report bundles, and temporary logs (git-ignored).

## 5. Local-First Constraints

- Designed to run on a CPU-based development laptop without GPU requirements.
- Default concurrency is `MAX_CONCURRENT_CASES=1`.
- No dependency on AWS/S3, PostgreSQL, Redis, Kubernetes, or mandatory Docker containers in early phases.
- Live LLM evaluation and live target integrations are disabled by default.
