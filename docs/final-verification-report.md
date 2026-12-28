# EvalGuard AI — Final Verification Report (Release Cleanup)

**Release Scope Status:** **LOCAL RELEASE VERIFIED** (local-first portfolio release scope; **not** production-deployed or externally certified).

## Final Automated Verification Counts

| Suite | Command | Result | Duration |
| --- | --- | --- | --- |
| Backend + SDK/CLI | `TEST_MYSQL_DATABASE=evalguard_test pytest backend/tests sdk/tests -q` | **73/73 passed** (`exit 0`) | `2m54s` |
| Frontend Vitest | `npm test` (`frontend/`) | **24/24 passed** (`14` files, `exit 0`) | `55.46s` |
| TypeScript | `npm run typecheck` | **0 errors** (`exit 0`) | — |
| ESLint | `npm run lint` | **0 errors, 1 pre-existing warning** (`AuthContext.tsx`) | — |
| Frontend Build | `npm run build` | **Passed** (`index-Df398QSw.js`, `index-BvTPHIYf.css`) | `10.55s` |
| Python deps | `pip check` | **No broken requirements** (`exit 0`) | — |

## Code Quality & Dependency Audit

- **Ruff (`ruff check --fix`):** Fixed **25** safe import-order/unused-import/formatting issues (`388 → 363` remaining: `356` `E501` line-too-long, `2` `B023` synchronous-only loop closures in `worker.py`, `2` `SIM105`, `1` `SIM108`, `1` `SIM117`, `1` `PYI034`). Zero behavior changes.
- **React Router (`npm audit --omit=dev`):** Installed `react-router-dom@6.30.6` (latest 6.x). No patched 6.x release exists; the 4 advisories (`GHSA-wrjc-x8rr-h8h6`, `GHSA-337j-9hxr-rhxg`, `GHSA-7m2v-44vx-v55w`, `GHSA-x8j4-g9rr-8j87`) require a breaking upgrade to `react-router-dom@7.18.8`. Intentionally **not** force-upgraded. SSR hydration injection (`GHSA-337j-9hxr-rhxg`) does not apply to this static Vite SPA; remaining advisories are documented residual risks for any future public deployment.
- **All npm advisories (incl. dev):** `10` total (`4` moderate, `3` high, `3` critical — `8` in dev-only tooling).

## Persistent Demonstration Workspace (`evalguard` MySQL 8)

Seeded via real FastAPI APIs and real `EvaluationWorker` under `evalguard-demo@example.com`:
- **FinSight Replay Project (`31752c94-ad2f-4db3-b983-f8c79caae6cd`):** `2` runs (`12/12` baseline vs `9/12` defective, `3` critical regressions: `NUMERIC_MISMATCH`, `PERIOD_MISMATCH`, `MISSING_CITATION`), comparison `51fccb43-2c85-4483-8c1c-70226115b7bd`, `NO_GO` gate, `NOT_APPROVED` sign-off, immutable JSON report.
- **Refund Agent Project (`74a91b9d-a8cd-4a3a-b5c0-b28a25cce164`):** `2` runs (`20/20` baseline vs `8/20` missing-approval defective, `12` regressions, `-60 pp`), comparison `c8ea82a1-813e-4acf-a040-65e56c0fb687`, `NO_GO` gate, `NOT_APPROVED` sign-off, exported `report-948bc29d.json` (`37,915` bytes).
- **Note:** Mutation campaigns and consistency repeat groups are verified by the automated regression suite; they were not separately seeded into the demo account in this cleanup pass.

## Fresh vs. Inherited Benchmark Evidence

- **Freshly executed in this cleanup pass:** FinSight Replay (`12/12` vs `9/12`, `3` regressions, `NO_GO`), Refund Agent (`20/20` vs `8/20`, `12` regressions, `NO_GO`), Phase 13 challenge dataset test (`8` cases, SHA-256 `5dba8d6c...1f4362`), and full `73/73` + `24/24` suites.
- **Inherited from earlier verified phases (re-checked via regression suite, not separately re-run as standalone UI demos):** Generic `22/22` fixture benchmark, FinSight `3/3` recovered read-only live evidence, `12/12` mutation benchmark (`3/3` controls `CONTROL_PASSED`), `SIMULATED_FIXTURE` calibration (`20` dev / `30` held-out).

## Git & Secret Hygiene

- `git check-ignore` verified `.env`, `backend/.env`, `storage/`, `frontend/node_modules`, and `.venv` are all properly ignored.
- All live flags remain disabled: `ENABLE_LIVE_EVAL=false`, `ENABLE_LIVE_JUDGE=false`, `ENABLE_FINSIGHT_LIVE=false`, `MAX_RUN_COST_USD=0.0`.
- No commits, pushes, deployments, SDK publications, or external LLM calls were performed.
