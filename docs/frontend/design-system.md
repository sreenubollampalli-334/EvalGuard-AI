# EvalGuard AI — Design System (Phase 12)

## Brand & Semantic Tokens

Defined in `frontend/src/index.css` with full light and dark theme support persisted in `localStorage` (`evalguard_theme`):

| Token | Light | Dark | Usage |
| --- | --- | --- | --- |
| `--color-navy` | `#10243C` | `#10243C` | Top bar, auth brand panel, primary ink |
| `--color-teal` | `#087F80` | `#087F80` | Primary actions, active nav accent, focus ring |
| `--color-mint` | `#DFF4EF` | `rgba(8,127,128,0.30)` | Active sidebar pill, completed LangGraph stages |
| `--color-slate` | `#526577` | `#A6B7CA` | Secondary labels, metadata, neutral status |
| `--color-success` | `#067647` | `#47CD89` | `ELIGIBLE`, `PASSED`, `CONTROL_PASSED` |
| `--color-danger` | `#B42318` | `#F97066` | `NO_GO`, `FAILED`, critical assertions |
| `--color-warning` | `#B54708` | `#FDB022` | `REVIEW_NEEDED`, `UNVERIFIED`, caution states |

## Accessibility & Responsive Rules

- Visible `:focus-visible` ring (`2px solid var(--color-teal)`) on all interactive controls.
- `@media (prefers-reduced-motion: reduce)` respected globally.
- Desktop collapsible sidebar (`248px` / `68px`); mobile slide-over drawer (`<= 900px`) with backdrop.
- `table-scroll` wrapper prevents horizontal page overflow on narrow viewports.
- Dependencies added conservatively: `lucide-react` (SVG icon library only).
