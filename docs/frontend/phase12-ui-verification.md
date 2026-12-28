# Phase 12 — UI/UX Verification Notes

Verification executed against real local FastAPI (`127.0.0.1:8000`), MySQL 8 (`evalguard`), and Vite (`127.0.0.1:5173`), with all live provider flags disabled (`ENABLE_LIVE_EVAL=false`, `ENABLE_LIVE_JUDGE=false`, `ENABLE_FINSIGHT_LIVE=false`).

## Automated Checks

- Frontend: `npm test`, `npm run typecheck`, `npm run lint`, `npm run build`
- Backend: full `pytest backend/tests -q` against isolated `evalguard_test`
- SDK & CLI: `pytest sdk/tests -v`

## Responsive Viewport Matrix

- `1440px` desktop: collapsible sidebar + project switcher + KPI grid
- `1024px` compact desktop: sidebar + clean wrapping header
- `768px` tablet: mobile menu drawer + fallback project nav + scrollable tables
- `390px` mobile: zero unintended horizontal overflow, accessible split auth stack

Screenshots from the browser verification run are stored under the conversation artifact directory (`browser_evidence/`).
