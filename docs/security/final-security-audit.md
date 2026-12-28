# EvalGuard AI — Final Security Audit Summary

Scope: local code review, automated regression tests, and dependency audits using synthetic accounts only. **Not** a professional penetration test or security certification.

## Verified Controls

- **Authentication:** Argon2id password hashing, short-lived JWT access tokens, rotating HttpOnly refresh cookies with family revocation on replay, CSRF origin validation, in-memory login rate limiting.
- **Authorization:** Project-scoped RBAC (`OWNER` / `DEVELOPER` / `REVIEWER`), cross-project isolation, last-owner protection, archived-project write blocks, non-overridable `NO_GO` release gates.
- **Input & Execution Safety:** Strict server-controlled adapter allowlists, loopback-only live FinSight URLs, path-traversal prevention on fixture/replay files, Decimal monetary math, escaped JUnit XML/HTML reports, zero arbitrary code execution.
- **Live Spend & Secret Hygiene:** `ENABLE_LIVE_EVAL=false`, `ENABLE_LIVE_JUDGE=false`, `ENABLE_FINSIGHT_LIVE=false`, `MAX_RUN_COST_USD=0.0`; strict `PAID_LIVE` budget admission (client `is_live_paid=False` cannot bypass); unique `(run_id, call_id)` on `usage_records`; `.env` ignored by Git; secrets redacted from logs and responses.

## Accepted Local-Scope Limitations

- `react-router-dom@6.x` carries `2` transitive prod advisories (`GHSA-wrjc-x8rr-h8h6` et al.); upgrading to v7 is a breaking major change intentionally deferred.
- `ruff check` reports `388` style/formatting findings (mostly `E501` and `I001`); no runtime errors.
- Login rate limiter is in-memory (single-process local scope).
