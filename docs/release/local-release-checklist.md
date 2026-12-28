# EvalGuard AI — Local Release Checklist

- [x] MySQL 8 `evalguard` migrated to `0009_phase10_hardening` (`34` application tables).
- [x] Safe defaults verified: `ENABLE_LIVE_EVAL=false`, `ENABLE_LIVE_JUDGE=false`, `ENABLE_FINSIGHT_LIVE=false`, `MAX_RUN_COST_USD=0.0`.
- [x] Zero external LLM API calls made without explicit authorization.
- [x] `.env` ignored by Git; no credentials hardcoded in source or docs.
- [x] `pip check` clean (`0` broken requirements).
- [x] Backend pytest suite passing on isolated `evalguard_test`.
- [x] SDK/CLI suite passing (`evalguard-sdk` editable installed).
- [x] Frontend `npm test`, `typecheck`, `lint`, and `build` passing.
- [x] Local CI release-gate demos verified (`NO_GO` exit `1`, `ELIGIBLE` exit `0`, `human_sign_off_status=NOT_APPROVED`).
- [x] Independent challenge dataset added (`phase13_challenge_v1.jsonl`, SHA-256 recorded).
- [ ] Live LLM provider smoke test (requires explicit user authorization).
- [ ] Human review of `synthetic_unreviewed` calibration datasets.
- [ ] Hosted GitHub Actions execution (requires user push/authorization).
