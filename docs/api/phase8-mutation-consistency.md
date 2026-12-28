# Phase 8 — Mutation Testing & Repeated-Run Consistency

## Database Schema (Alembic `0005_phase8_mutation_consistency`, 29 app tables)
- `mutation_specs` — Immutable declarative mutation specifications (no executable code allowed).
- `mutation_campaigns` — Immutable baseline/dataset/evaluator/budget snapshots with reconstructed status.
- `mutation_campaign_members` — Unique `(campaign_id, mutation_spec_id)` and `idempotency_key` preventing duplicate child runs on restart.
- `mutation_results` — Mutant-level classifications (`KILLED`, `SURVIVED`, `UNRESOLVED`, `INVALID`, `EQUIVALENT`) with evidence and authorized equivalent-mutant exclusions.
- `repeat_groups` — Repeated-run consistency group configurations (offline/replay/sandbox only).
- `repeat_group_members` — Unique `(repeat_group_id, repetition_index)` and `idempotency_key` linking distinct persisted `runs`.

## Pure Deterministic Engines (`backend/app/mutations/engine.py`)
- `classify_mutant()`: Mutant-level classification (a mutant affecting 12 cases counts as 1 mutant in the denominator). Timeouts/interrupted/unresolved runs are classified `UNRESOLVED`, never `KILLED`. Already-failing baseline cases produce `INVALID`.
- `compute_mutation_metrics()`: `mutation_score_pct = KILLED / (KILLED + SURVIVED) * 100` (`null` when denominator is 0), plus `evaluated_coverage_pct`, `critical_detection_rate_pct`, and per-category breakdown.
- `compute_consistency_metrics()`: `verdict_consistency = most_frequent_verdict_count / comparable_completed_repetitions`, reported **separately** from `planned_pass_rate`, `decided_pass_rate`, `tool_selection_consistency`, numeric min/max, P50/P95 latency, and `critical_failure_occurrences`.

## API Endpoints (`/api/v1`)
- `POST/GET /projects/{project_id}/mutations`, `GET /mutations/{mutation_id}`
- `POST/GET /projects/{project_id}/mutation-campaigns`, `GET /mutation-campaigns/{campaign_id}`, `GET /mutation-campaigns/{campaign_id}/results`, `POST /mutation-campaigns/{campaign_id}/cancel`
- `POST /mutation-results/{result_id}/exclude` (`OWNER`/`REVIEWER` only, requires `SURVIVED` mutant + `reason` + `evidence_reference`)
- `POST/GET /projects/{project_id}/repeat-groups`, `GET /repeat-groups/{group_id}`, `GET /repeat-groups/{group_id}/results`, `POST /repeat-groups/{group_id}/cancel`

## Honest Scope Distinction
- All Phase 8 repeat groups measure **simulated offline/sandbox variability**; actual LLM stochastic nondeterminism is deferred to later live-provider phases.
