# EvalGuard AI — Evaluation Strategy (Planned)

> **Status:** Design document created in Phase 0. The evaluation engine will be implemented starting in Phase 3.

## 1. Guiding Principles

1. **Deterministic checks first.** Objective assertions (exact numerical calculations, schema conformity, required tool calls, approval events, forbidden actions) must be verified with deterministic Python code rather than an LLM.
2. **Critical failures are non-overridable.** If a deterministic or policy check fails with `critical` severity, the case fails and the release gate flags it. An LLM judge score can **never** override or soften a critical failure.
3. **Evidence-backed findings.** Every failure must cite concrete evidence from the input, expected outcome, target output, or execution trace.
4. **Reproducible synthetic baselines.** Dev and holdout datasets (`evaluation/datasets/dev/`, `evaluation/datasets/holdout/`) and fixtures (`evaluation/fixtures/`) are version-controlled separately from generated results (`evaluation/results/`).
5. **No fabricated metrics.** Only actually executed runs are recorded and reported.

## 2. Evaluation Layers

| Layer | Phase | Method | Examples |
| --- | :---: | --- | --- |
| Numerical & exact checks | 3 | Deterministic | Arithmetic tolerance checks, currency/percentage checks |
| Schema & contract checks | 3 | Deterministic | Required JSON fields, data types, citation format |
| Tool & approval trace checks | 3 / 7 | Deterministic | Required approval event before refund execution |
| Business policy checks | 7 | Deterministic | Max refund thresholds, eligible order windows, forbidden actions |
| Mutation & consistency tests | 8 | Deterministic + Comparative | Paraphrase invariance, numeric perturbation sensitivity |
| Rubric / LLM-as-a-judge | 9 | Optional LLM (bounded budget) | Groundedness, explanation clarity, qualitative reasoning |

## 3. Initial Starter Fixtures (Phase 0)

Three synthetic JSON fixtures exist in `evaluation/fixtures/` strictly as starter test data:

1. `numeric_calculation_correct.json` — Simple fictional order subtotal, discount, and tax calculation with a correct target output.
2. `numeric_calculation_incorrect.json` — Same style fictional calculation where the target output contains an independently verifiable arithmetic error.
3. `refund_missing_approval.json` — Mock refund trace where a refund execution event occurs without the required human approval event.

## 4. Budget and Safety Controls

When optional live model evaluation is enabled in later phases, runs must enforce:

- `ENABLE_LIVE_EVAL=false` by default
- `MAX_CASES_PER_RUN=50`
- `MAX_CONCURRENT_CASES=1`
- `REQUEST_TIMEOUT_SECONDS=30`
- `MAX_RETRIES=1`
- `MAX_LIVE_MODEL_CALLS=20`
- `MAX_RUN_SECONDS=300`
- `MAX_RUN_COST_USD=0`
