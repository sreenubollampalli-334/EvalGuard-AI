
# EvalGuard AI

### AI Agent Evaluation, Reliability Engineering & Release Governance Platform

**Evaluate. Detect. Govern. Release with Confidence.**

![Python](https://img.shields.io/badge/Python-3.12-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688)
![LangGraph](https://img.shields.io/badge/LangGraph-Orchestration-green)
![React](https://img.shields.io/badge/React-TypeScript-61DAFB)
![MySQL](https://img.shields.io/badge/MySQL-8.0-blue)
![Tests](https://img.shields.io/badge/Local_Tests-97%2F97-success)
![Status](https://img.shields.io/badge/Status-Local_Release_Verified-success)

## Overview

EvalGuard AI is a full-stack AI reliability engineering platform designed to help engineering teams evaluate AI applications, detect quality regressions, validate agent behavior, enforce business policies, and make evidence-backed release decisions.

Unlike conventional AI applications that focus primarily on generating responses, EvalGuard AI focuses on determining whether those responses and actions are correct, reliable, and eligible for release.

The platform integrates two complementary target applications:

- **FinSight AI** — Knowledge-based financial research evaluation.
- **Simulated Refund Agent** — Action-based business policy evaluation.

---

## Real-World Problem

AI-powered applications can produce convincing responses while silently introducing incorrect information, unsafe actions, hallucinations, or business policy violations.

Common challenges include:

- Financial answers containing incorrect values or fiscal periods.
- Missing or invalid supporting citations.
- AI agents executing actions without required approval.
- Quality regressions after model, prompt, or retrieval changes.
- Inconsistent behavior across repeated executions.
- Weak evaluation rules that fail to detect critical defects.
- Lack of reproducible evidence for release decisions.
- Uncontrolled external LLM usage and costs.

Traditional unit tests remain important, but AI applications also require evaluation of generated outputs, observable tool behavior, execution traces, and business policies.

EvalGuard AI addresses these challenges through an independent evaluation and release-governance layer.

---

## Solution

EvalGuard AI provides a complete evaluation lifecycle:

1. Register an AI application as an evaluation target.
2. Create immutable target and dataset versions.
3. Configure deterministic or qualitative evaluation rules.
4. Execute test scenarios through a durable evaluation worker.
5. Collect normalized responses and observable tool evidence.
6. Evaluate correctness, safety, and business policies.
7. Compare baseline and candidate versions.
8. Identify regressions and evidence-backed failure causes.
9. Evaluate release policies.
10. Generate machine-readable evaluation reports.

Critical deterministic failures cannot be overridden by an LLM judge or human approval.

Automated release eligibility remains separate from human sign-off.

---

## Key Features

### Target & Dataset Management

- Project-scoped target application registry.
- Immutable target configurations.
- Versioned evaluation datasets.
- JSONL and CSV dataset imports.
- Import validation and preview.
- SHA-256 content hashing.
- Typed test cases and evaluator configurations.

### Deterministic Evaluation Engine

- Exact-match assertions.
- Decimal-based numeric tolerance.
- Financial unit and fiscal-period validation.
- JSON Schema validation.
- Citation identifier verification.
- Required tool and argument validation.
- Tool execution sequence validation.
- Duplicate simulated action detection.
- Business policy evaluation.

### LangGraph Execution & Observability

- Separate durable evaluation worker.
- MySQL-backed job queue.
- Atomic job claiming.
- Worker heartbeat and lease fencing.
- LangGraph case orchestration.
- SQLite checkpoint persistence.
- Conservative interrupted-run recovery.
- Authenticated Server-Sent Events.
- Live execution timeline.
- Assertion-level evidence inspection.

### Regression Intelligence

- Baseline-versus-candidate comparison.
- Regression and improvement detection.
- Coverage regression detection.
- Critical failure identification.
- Deterministic root cause attribution.
- Expected-versus-observed evidence.
- Immutable evaluation reports.

### Release Governance

- Versioned release policies.
- Automated release recommendations:
  - ELIGIBLE
  - REVIEW_NEEDED
  - NO_GO
- Mandatory critical safety gates.
- Non-overridable NO_GO decisions.
- Role-based human sign-off.
- Append-only reviews.
- JSON and HTML report exports.

### Mutation & Consistency Testing

- Controlled defect injection.
- Mutation kill and survival classification.
- Critical mutation detection.
- Separate good-control acceptance metrics.
- Repeated-run consistency evaluation.
- Tool selection consistency.
- Numeric output variability.
- P50 and P95 latency metrics.

### Advanced AI Evaluation

- Structured qualitative rubrics.
- Claim-level groundedness assessment.
- LLM-as-a-judge adapter architecture.
- Judge output validation.
- Calibration confusion matrices.
- False-pass and false-fail metrics.
- Multi-turn conversation evaluation.
- Synthetic prompt-injection resistance tests.
- Deterministic safety overrides.

### Provider Budget & Analytics

- Gated external provider integration.
- Verified model rate cards.
- Pre-dispatch budget enforcement.
- Token usage accounting.
- Target and judge cost separation.
- Provider request identification.
- Unknown-cost handling.
- Zero-cost budget protection.

### Developer SDK & CI Integration

- Installable Python SDK.
- HTTP-based typed client.
- Command-line evaluation interface.
- Declarative configuration.
- JSON, HTML and JUnit XML reports.
- Automated release-gate exit codes.
- GitHub Actions workflow.

---

## System Architecture

```mermaid
flowchart TD
    UI[React TypeScript Dashboard] --> API[FastAPI REST API]
    SDK[Python SDK and CLI] --> API
    CI[CI/CD Workflow] --> SDK

    API --> AUTH[Authentication and RBAC]
    API --> DB[(MySQL 8)]

    DB --> WORKER[Durable Evaluation Worker]
    WORKER --> GRAPH[LangGraph Orchestration]

    GRAPH --> CHECKPOINT[(SQLite Checkpoints)]
    GRAPH --> ADAPTER[Target Adapter Registry]

    ADAPTER --> FIXTURE[Offline Fixtures]
    ADAPTER --> FIN[FinSight AI Replay]
    ADAPTER --> REFUND[Refund Agent Sandbox]
    ADAPTER --> MODEL[Gated LLM Provider]

    ADAPTER --> EVAL[Deterministic Evaluation Engine]

    EVAL --> EVIDENCE[Assertions and Evidence]
    EVIDENCE --> RCA[Root Cause Analysis]
    RCA --> REG[Regression Intelligence]
    REG --> GATE[Release Governance]

    GATE --> DECISION{Recommendation}
    DECISION --> ELIGIBLE[ELIGIBLE]
    DECISION --> REVIEW[REVIEW_NEEDED]
    DECISION --> NOGO[NO_GO]

    ELIGIBLE --> HUMAN[Human Sign-off]

    EVIDENCE --> DB
    WORKER --> DB
    DB --> API
    API -->|Authenticated SSE| UI
```

### Architecture Responsibilities

| Component | Responsibility |
|---|---|
| React + TypeScript | Interactive evaluation dashboard |
| FastAPI | REST APIs and authentication |
| MySQL | Authoritative persistent application state |
| LangGraph | Evaluation workflow orchestration |
| SQLite | Minimal graph checkpoint persistence |
| Evaluation Worker | Durable asynchronous execution |
| Target Adapters | Normalize different application behaviors |
| Evaluator Registry | Independent deterministic validation |
| Release Governance | Evidence-backed release recommendations |
| SDK and CLI | Developer and CI/CD integration |

---

## Evaluation Execution Workflow

```mermaid
flowchart TD
    A[Create Evaluation Run] --> B[Persist Durable Job]
    B --> C[Worker Claims Job]
    C --> D[Prepare Case]

    D --> E{Execution Allowed?}
    E -->|Yes| F[Execute Target]
    E -->|No| K[Finalize Case]

    F --> G{Valid Target Result?}
    G -->|Yes| H[Normalize Result]
    G -->|No| I[Classify Error]

    H --> J[Evaluate Deterministic Rules]
    J --> L[Aggregate Assertions]
    L --> K
    I --> K

    K --> M[Persist Results and Events]
    M --> N[Generate Run Summary]
    N --> O[Compare Baseline and Candidate]
    O --> P[Evaluate Release Policy]
```

MySQL is the authoritative store for job ownership, attempts, assertions, execution events, and terminal results.

LangGraph orchestrates individual case execution, while SQLite stores minimal checkpoint references.

Interrupted executions are handled conservatively instead of silently retrying uncertain actions.

---

## Target Application Integrations

### Integration 1: FinSight AI

FinSight AI is a multi-agent financial research application using SEC filing information, hybrid retrieval, deterministic financial tools, and citation-backed research.

EvalGuard evaluates:

- Financial metric correctness.
- Fiscal-year and period consistency.
- Currency and unit validation.
- Citation identifiers.
- Financial tool selection.
- Observable tool arguments.
- Regression between application versions.

#### FinSight Benchmark

| Target Version | Passed | Pass Rate |
|---|---:|---:|
| Baseline replay | 12/12 | 100% |
| Defective replay | 9/12 | 75% |

Detected failures:

- Incorrect financial value.
- Missing citation.
- Fiscal-period mismatch.

**Result: 3 critical regressions — NO_GO**

The benchmark uses recorded financial research evidence and controlled replay variants.

---

### Integration 2: Simulated Refund Agent

The Refund Agent demonstrates evaluation of an action-based business automation workflow.

It uses fictional orders, deterministic refund policies, typed tools, and isolated simulated transactions.

Its workflow validates:

- Order ownership.
- Order delivery status.
- Return-window eligibility.
- Refund amount calculation.
- Remaining refundable balance.
- Approval scope and expiry.
- Approval-before-action ordering.
- Duplicate refund prevention.

```mermaid
flowchart TD
    A[Refund Request] --> B[Retrieve Order]
    B --> C[Verify Ownership]
    C --> D[Retrieve Refund Policy]
    D --> E[Check Eligibility]

    E -->|Eligible| F[Calculate Amount]
    E -->|Ineligible| X[Reject Request]

    F --> G{Approval Required?}
    G -->|Yes| H[Validate Mock Approval]
    G -->|No| I[Process Mock Refund]

    H -->|Valid| I
    H -->|Invalid| X

    I --> J[Get Refund Status]
    J --> K[Record Observable Evidence]
    X --> K
```

#### Refund Agent Benchmark

| Target Version | Passed | Pass Rate |
|---|---:|---:|
| Baseline | 20/20 | 100% |
| Missing-approval defective candidate | 8/20 | 40% |

- Pass-rate reduction: 60 percentage points.
- Critical regressions detected: 12.
- Release recommendation: NO_GO.
- Human approval override: Blocked.

All refund transactions are simulated. No real customer data or payment gateways are used.

---

## Verified Benchmark Results

| Benchmark | Reported Result |
|---|---:|
| Backend automated tests | 68/68 |
| Frontend automated tests | 24/24 |
| SDK and CLI tests | 5/5 |
| Total automated tests | 97/97 |
| Deterministic evaluator verdict agreement | 22/22 |
| FinSight baseline replay | 12/12 |
| FinSight defective replay | 9/12 |
| Refund Agent baseline | 20/20 |
| Refund Agent defective candidate | 8/20 |
| Controlled genuine mutations detected | 12/12 |
| Critical mutations detected | 11/11 |
| Good controls accepted | 3/3 |
| Application database tables | 34 |

These are locally verified results from controlled benchmarks.

They do not establish universal AI reliability, production-scale performance, or actual business savings.

### Mutation Testing

| Target | Genuine Mutants Detected |
|---|---:|
| Generic deterministic fixtures | 3/3 |
| FinSight replay | 4/4 |
| Refund Agent sandbox | 5/5 |
| Total | 12/12 |

Good controls are excluded from the mutation score denominator.

### Consistency Testing

| Experiment | Pass Rate | Verdict Consistency |
|---|---:|---:|
| Stable correct | 100% | 100% |
| Stable incorrect | 0% | 100% |
| Controlled variable | 66.7% | 66.7% |
| Refund Agent baseline repetitions | 100% | 100% |

Correctness and consistency are measured separately.

These experiments use controlled offline variability rather than actual stochastic LLM inference.

---

## Local Performance

Benchmarked on:

- Intel Core i3-10110U
- 2 CPU cores / 4 threads
- 7.8 GB RAM
- Windows 11
- Python 3.12
- MySQL 8

| Endpoint | P50 | P95 |
|---|---:|---:|
| GET /health | 9.51 ms | 16.07 ms |
| GET /ready | 12.68 ms | 22.28 ms |

Each endpoint was measured using five warm-up requests and 30 sequential test requests.

These results represent local development performance, not production load capacity.

---

## Technology Stack

| Layer | Technology |
|---|---|
| Programming Languages | Python, TypeScript, SQL |
| Backend | FastAPI, Pydantic |
| Frontend | React, TypeScript, Vite, Lucide |
| Database | MySQL 8 |
| ORM | SQLAlchemy |
| Migrations | Alembic |
| Agent Orchestration | LangGraph, LangChain Core |
| Checkpointing | SQLite |
| Authentication | JWT, Argon2id |
| Real-time Communication | Server-Sent Events |
| Provider Integration | Groq, HTTPX |
| Evaluation | Custom deterministic evaluator registry |
| Automated Testing | Pytest, Vitest |
| Developer Tooling | Python SDK, CLI |
| CI/CD | GitHub Actions |

---

## Repository Structure

```text
EvalGuard-AI/
├── backend/
│   ├── app/
│   │   ├── adapters/
│   │   ├── api/
│   │   ├── core/
│   │   ├── database/
│   │   ├── evaluators/
│   │   ├── graph/
│   │   ├── models/
│   │   ├── mutations/
│   │   ├── repositories/
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── main.py
│   │   └── worker.py
│   ├── migrations/
│   └── tests/
├── frontend/
│   ├── src/
│   └── tests/
├── integrations/
│   ├── finsight/
│   └── refund_agent/
├── evaluation/
│   ├── datasets/
│   ├── fixtures/
│   └── examples/
├── sdk/
├── docs/
├── .github/workflows/
├── .env.example
├── .gitignore
└── README.md
```

---

## Local Installation

### Prerequisites

- Python 3.12
- Node.js 22 recommended
- MySQL Server 8
- Git

No GPU, Docker, Redis, Kubernetes, AWS, or paid API key is required for offline execution.

### 1. Clone the repository

```bash
git clone https://github.com/sreenubollampalli-334/EvalGuard-AI.git

cd EvalGuard-AI
```

### 2. Create a Python virtual environment

Windows PowerShell:

```powershell
py -3.12 -m venv .venv

.\.venv\Scripts\Activate.ps1
```

### 3. Install Python dependencies

```bash
pip install -r backend/requirements.txt

pip install -e sdk
```

### 4. Configure environment variables

```powershell
Copy-Item .env.example .env
```

Generate two distinct strong random secrets for:

- APP_SECRET_KEY
- JWT_SECRET

Configure your local MySQL credentials.

Keep live execution disabled for initial testing:

```env
ENABLE_LIVE_EVAL=false
ENABLE_LIVE_JUDGE=false
ENABLE_FINSIGHT_LIVE=false
MAX_RUN_COST_USD=0
```

Never commit the actual `.env` file.

### 5. Configure MySQL

Create the `evalguard` database and a dedicated application user.

Follow the database provisioning instructions in:

[Database Security & Setup](docs/security/security-boundaries.md)

Apply database migrations:

```powershell
cd backend

alembic upgrade head
```

### 6. Start the backend

Terminal 1, from `backend/`:

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### 7. Start the evaluation worker

Terminal 2, from `backend/`, with the virtual environment activated:

```bash
python -m app.worker
```

The worker is required to process queued evaluation runs.

### 8. Start the frontend

Terminal 3:

```bash
cd frontend

npm ci

npm run dev
```

### Application URLs

| Service | URL |
|---|---|
| Application | http://127.0.0.1:5173 |
| Backend API | http://127.0.0.1:8000 |
| Swagger UI | http://127.0.0.1:8000/docs |
| Health | http://127.0.0.1:8000/health |
| Readiness | http://127.0.0.1:8000/ready |

---

## Python SDK & CLI

Install the locally available SDK:

```bash
pip install -e sdk
```

Check backend health:

```bash
evalguard --json health
```

List accessible projects:

```bash
evalguard --interactive --json projects list
```

Run a declarative evaluation:

```bash
evalguard --interactive --json evaluate --config path/to/config.json
```

Use your own project, version, dataset, evaluator and policy identifiers in the configuration.

### CLI Exit Codes

| Exit Code | Meaning |
|---|---|
| 0 | ELIGIBLE or successful utility command |
| 1 | NO_GO release recommendation |
| 2 | REVIEW_NEEDED or incomplete evidence |
| 3 | Configuration, authentication, execution or connection error |

Automated eligibility does not represent human approval.

See the [SDK documentation](sdk/README.md) for additional commands.

---

## Security & Reliability

- Argon2id password hashing.
- Short-lived JWT access tokens.
- Rotating HttpOnly refresh cookies.
- Refresh-token replay detection.
- Role-based project authorization.
- Cross-project isolation.
- Strict adapter allowlists.
- Controlled loopback-only FinSight live integration.
- Input and import validation.
- Immutable dataset and target versions.
- Durable worker lease fencing.
- Sanitized audit events.
- Escaped report exports.
- Provider budget enforcement.
- Non-overridable critical release gates.

Live provider calls are disabled by default.

---

## Running Tests

Backend tests:

```bash
cd backend

pytest -v
```

SDK and CLI tests, from the repository root:

```bash
pytest sdk/tests -v
```

Frontend verification:

```bash
cd frontend

npm test
npm run typecheck
npm run lint
npm run build
```

For real MySQL integration tests, configure the isolated
`evalguard_test` database and set `TEST_MYSQL_DATABASE`
according to the repository's test documentation.

Never use the main development database for destructive
migration tests.

---

## Documentation

- [Architecture Overview](docs/architecture/system-overview.md)
- [Implementation Roadmap](docs/implementation-roadmap.md)
- [Final Verification Report](docs/final-verification-report.md)
- [Evaluation Benchmark Report](docs/evaluation/final-benchmark-report.md)
- [Security Audit](docs/security/final-security-audit.md)
- [Performance Benchmarks](docs/performance/local-benchmarks.md)
- [SDK & CLI Guide](docs/api/phase11-sdk-cli-ci.md)
- [Frontend Design System](docs/frontend/design-system.md)
- [Demo Workflow](docs/frontend/demo-workflow.md)
- [Recruiter Demo Guide](docs/demo/recruiter-demo-guide.md)
- [Release Checklist](docs/release/local-release-checklist.md)

---

## Current Release Status

All 14 planned implementation phases are complete within
the local portfolio release scope.

**Status: LOCAL RELEASE VERIFIED**

- Local automated tests: 97/97 passed.
- FinSight replay integration: Verified.
- Simulated Refund Agent: Verified.
- Durable evaluation worker: Verified.
- Mutation and consistency evaluation: Verified.
- SDK and CLI: Locally verified.
- GitHub Actions: Configured; see Actions for latest status.
- Cloud deployment: Not performed.

---

## Known Limitations

- Actual external live LLM inference and live judge
  calibration remain unexecuted.
- Advanced evaluation datasets include synthetic,
  unreviewed labels.
- Refund transactions are simulated.
- Controlled mutation benchmarks do not establish
  universal defect detection.
- The first hosted CI run encountered a MySQL
  migration foreign-key compatibility error.
- Remaining security dependency advisories and code
  quality findings are documented in the final
  verification report.
- Production-scale load testing, distributed
  deployment, and external security certification
  have not been performed.
- The Python SDK is locally installable and has not
  been published to PyPI.

---

## Author

### Sreenu Bollampalli

B.Tech Computer Science & Engineering  
RGUKT RK Valley | Class of 2028

Interested in:

- Full-Stack AI Engineering
- Generative AI
- Agentic AI
- AI Reliability Engineering
- Software Engineering
- Backend System Design

GitHub:
https://github.com/sreenubollampalli-334

---

Built to demonstrate that reliable AI engineering
requires more than generating intelligent responses.

**It requires measurable correctness, reproducible
evidence, controlled execution, and responsible
release decisions.**
