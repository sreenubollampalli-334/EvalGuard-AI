# Phase 9 — Advanced AI Evaluation

## Layered Evaluation Architecture
1. **Layer 1 (Deterministic):** Existing exact, numeric, schema, citation, tool, and business policy evaluators.
2. **Layer 2 (Claim & Evidence Provenance):** Typed `ClaimEvaluation` (`SUPPORTED`, `CONTRADICTED`, `INSUFFICIENT_EVIDENCE`, `NOT_ASSESSED`) and `compute_groundedness_metrics()` (`None` when denominator is zero; never drops unassessed claims).
3. **Layer 3 (Structured Qualitative Judge):** Provider-independent `JudgeAdapter`, strict validator `validate_judge_output()` (rejects invalid JSON, out-of-range 0–4 scores, unknown evidence refs, and inconsistent PASS verdicts with low scores), offline `FixtureJudgeAdapter` (`SIMULATED_FIXTURE`), and disabled-by-default `GroqLiveJudgeAdapter` (`ENABLE_LIVE_JUDGE=false`).
4. **Layer 4 (Human Review):** Uncertain/invalid judgments route to `REVIEW_REQUIRED`.

**Hard Rule:** If any critical deterministic assertion fails on a `case_run`, Layer-1 protection **always** overrides the judge verdict to `FAIL` (`overridden_by_deterministic=True`).

## Database Schema (Alembic `0007_phase9_advanced_eval`, 32 app tables)
- `rubric_versions` — Immutable 0–4 scale rubric definitions with SHA-256 hash.
- `judge_evaluations` — Persisted judge verdicts, dimension scores, claim results, groundedness metrics, evidence refs, latency, usage (`null` when unavailable), and `overridden_by_deterministic`.
- `calibration_runs` — Persisted calibration metrics, confusion matrices, dataset label (`CALIBRATION_DEV` / `HELD_OUT`), and honest `label_provenance` (`synthetic_unreviewed` / `human_reviewed`).

## Calibration & Held-Out Datasets
- `evaluation/datasets/dev/phase9_calibration_20.jsonl` — 20 calibration examples (`synthetic_unreviewed`).
- `evaluation/datasets/holdout/phase9_holdout_30.jsonl` — 30 held-out examples (`synthetic_unreviewed`).
- `FixtureJudgeAdapter` results are **simulated contract checks** and do **not** represent live LLM calibration.

## API Endpoints (`/api/v1`)
- `POST/GET /projects/{project_id}/rubrics`, `GET /rubrics/{rubric_id}`
- `POST /case-runs/{case_run_id}/judge-evaluate`, `GET /case-runs/{case_run_id}/judge-evaluations`
- `POST/GET /projects/{project_id}/calibrations`, `GET /calibrations/{calibration_id}`
