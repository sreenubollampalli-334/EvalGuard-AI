# EvalGuard AI — Final Benchmark Report

All metrics below are reproduced from verified local offline/replay/sandbox runs. Zero external LLM calls were executed.

| Benchmark | Execution Mode | Dataset / Scope | Verified Result | Notes |
| --- | --- | --- | --- | --- |
| Generic deterministic suite | `OFFLINE_FIXTURE` | 22 cases (`phase3_offline_scenarios.jsonl`) | `22/22` correct evaluator verdicts | Exact/numeric/schema/citation/tool rules |
| FinSight replay baseline | `FINSIGHT_REPLAY` | 12 cases (`phase6_finsight_dev.jsonl`) | `12/12` passed | Real captured FY2026 evidence |
| FinSight defective replay | `FINSIGHT_REPLAY` | 12 cases (deliberately mutated replay) | `9/12` passed (`3` regressions) | Gate: `NO_GO` |
| FinSight recovered live evidence | Read-only recovery replay | 3 previously captured research jobs | `3/3` passed after 0-indexed sequence fix | Not a fresh live rerun |
| Refund Agent baseline | `MOCK_AGENT_SANDBOX` | 20 cases (`phase7_refund_dev.jsonl`) | `20/20` passed | CLI exit `0`, `ELIGIBLE`, `NOT_APPROVED` |
| Refund Agent defective | `MOCK_AGENT_SANDBOX` | `refund_missing_approval_guard_v2` (20 cases) | `8/20` passed (`12` regressions) | CLI exit `1`, `NO_GO` |
| Mutation benchmark | Offline / Replay / Sandbox | 12 genuine mutants + 3 good controls | `12/12` `KILLED` (`100.0%`), `11/11` critical, `3/3` `CONTROL_PASSED` | Good controls excluded from denominator |
| Challenge dataset | Offline boundary test | 8 new cases (`phase13_challenge_v1.jsonl`) | Integrity & boundary checks PASS | `synthetic_unreviewed`, SHA-256 `5dba8d6c...1f4362` |
| Advanced calibration | `SIMULATED_FIXTURE` | 20 dev + 30 held-out | Fixture metrics verified | `synthetic_unreviewed`, NOT live LLM calibration |
