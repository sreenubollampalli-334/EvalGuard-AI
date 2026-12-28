# EvalGuard AI — Local Demonstration Workspace Workflow

All demo records must be created strictly through supported HTTP APIs and the real `EvaluationWorker` — never by inserting fabricated run, assertion, comparison, or release records directly into MySQL.

## Prerequisites

1. MySQL 8 running with `evalguard` (or isolated `evalguard_test`) migrated to `0009_phase10_hardening`.
2. Safe defaults intact: `ENABLE_LIVE_EVAL=false`, `ENABLE_LIVE_JUDGE=false`, `ENABLE_FINSIGHT_LIVE=false`.
3. Install the local SDK editable: `pip install -e sdk --no-deps`.

## Repeatable Offline Demo Flow

1. Start the backend (`uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000`) and worker (`python -m app.worker`).
2. Start the frontend (`npm --prefix frontend run dev`).
3. Register or sign in with a synthetic demo account (e.g., `demo@example.com`).
4. Create an isolated project (e.g., `EvalGuard Portfolio Demo`).
5. Register approved offline targets and import datasets from `evaluation/datasets/dev/`:
   - Generic fixture: `phase3_offline_scenarios.jsonl`
   - FinSight replay: `phase6_finsight_dev.jsonl`
   - Simulated Refund Agent: `phase7_refund_dev.jsonl`
6. Run baseline and defective variants via the UI or `evalguard evaluate --config evaluation/examples/...`.
7. Compare runs, evaluate release gates (`NO_GO` vs `ELIGIBLE`), run mutation benchmarks, and inspect `Project Overview`.

## Cleanup

Delete the synthetic demo user/project via SQL only on your local dev database or use the isolated `evalguard_test` database for automated verification.
