# Stage 3K first experiment proposal

**Status: PROPOSED ONLY — NOT AUTHORIZED — NOT EXECUTED.**

This document proposes one initial research experiment for later review. It does not create an experiment record, does not run a backtest, does not access restricted data, and does not authorize validation/OOS.

## 1. Research question

On BTC/IRT 1h candles within the authorized development range, does a simple Donchian breakout long-only rule, after realistic project cost assumptions, produce positive expectancy per trade compared with a flat/no-trade baseline, or is any apparent edge explained by randomness, costs, or trend-regime selection?

## 2. Falsifiable hypothesis

**H1 (proposed, not approved):** For BTC/IRT on `1h` candles, entering long on a breakout above the prior 20-bar Donchian high and exiting by the existing strategy exit rule produces mean net `R` > 0 after configured fee/spread/slippage/latency costs over the proposed development sample, with enough closed trades to be interpretable.

**Why falsifiable:** The hypothesis is contradicted if mean net `R` <= 0, if break-even cost multiplier <= 1.0 under the project cost model, if trade count is below the minimum interpretability threshold, or if reconciliation/provenance checks fail. It is not supported by gross PnL alone.

## 3. Null hypothesis / baseline expectation

**H0 (proposed):** Mean net `R` <= 0 after costs; observed performance is indistinguishable from no edge or is worse than flat/random controls under identical assumptions.

**Baselines (existing platform capability):** `buy_and_hold`, `random`, and optionally `sma_trend` as a simple trend comparator. These are controls, not endorsements.

## 4. Strategy definition and version requirements

| Item | Proposed value | Status |
| --- | --- | --- |
| Strategy | `donchian_breakout` | Existing registered baseline in `backend/app/services/backtest/baselines.py` |
| Strategy contract | Existing callable baseline contract via registry/adapter path | Existing capability |
| Strategy version | Must be captured from registry/capabilities at run time | Existing capability |
| Parameter set | `lookback=20`, `exit_lookback=10`, `stop_fraction=0.02`, `target_multiple=2`, `risk_fraction=0.01` (defaults; confirm at run creation) | Proposed design choice; defaults exist in code but must be frozen in experiment config |
| Code changes | None required for proposal | Existing capability |

## 5. Instrument and timeframe

| Item | Proposed value | Status |
| --- | --- | --- |
| Instrument | `BTCIRT` | Proposed; must match available market-data symbol in approved environment |
| Timeframe | `1h` | Existing supported timeframe |
| Venue/data source | Existing project market-data source for BTCIRT as recorded in dataset provenance | Existing capability, runtime availability not verified in this audit |

## 6. Required dataset characteristics

- Dataset must be within authorized development range only: `[2021-01-01T00:00:00Z, 2024-07-01T00:00:00Z)`.
- Candle series must be chronologically ordered, deduplicated, and bounded by `MAX_CANDLES` constraints.
- Dataset identity must be captured as Stage 3H 64-hex fingerprint with source IDs and manifest.
- Any gap, missing source, changed fingerprint, or unavailable provenance is a blocker for interpretation.

**Status:** Platform capability exists; runtime dataset presence/quality is **not verified** in this audit.

## 7. Proposed observation period

| Item | Proposed value | Label |
| --- | --- | --- |
| Development sample | `2021-01-01T00:00:00Z` to `2024-01-01T00:00:00Z` | Proposed design choice, inside authorized development range |
| Warm-up/context before first evaluated signal | At least 30 days before first evaluated decision (or >= 50 bars equivalent) | Proposed design choice; must be represented explicitly if used |
| Holdout/validation/OOS | None | Not authorized; excluded |

This period is a proposal only. It deliberately avoids the reserved interval and does not create a validation/OOS split.

## 8. Training and evaluation boundaries, if applicable

- No ML training. No parameter optimization.
- Single fixed parameter set, pre-specified before execution.
- If any parameter is changed after seeing results, that creates a new hypothesis version/experiment lineage and must be counted as selection-bias exposure.

## 9. Warm-up requirements

- Strategy requires lookback/history; run must include enough pre-start candles for Donchian windows.
- The execution/loader path must make warm-up/context explicit and exclude warm-up bars from evaluated performance where applicable.

**Status:** Platform has warm-up concepts in validation/execution; first simple development backtest must still document exact warm-up handling in its manifest/config.

## 10. Entry and exit assumptions

- Entry: long when close breaks above previous `lookback` high, per existing strategy code.
- Exit: per existing Donchian strategy exit logic (`exit_lookback`, stop/target behavior as implemented).
- No discretionary overrides, no manual trade filtering.
- Position state is isolated per run.

## 11. Position sizing and exposure assumptions

| Item | Proposed value | Status |
| --- | --- | --- |
| Initial capital | `100,000,000` IRT equivalent (or project-standard research capital; confirm) | Proposed design choice; requires confirmation |
| Sizing model | Risk/allocation behavior as implemented by strategy+engine; must be recorded | Existing capability |
| `risk_fraction` | `0.01` | Proposed/default |
| Max concurrent positions | Single-position engine assumption | Existing capability/constraint |
| Shorting | Disabled/not used for this hypothesis | Proposed design choice |

## 12. Fee, spread, slippage, and other execution-cost assumptions

| Cost | Proposed value | Label |
| --- | --- | --- |
| Fee | Use project default/configured research assumption; must be recorded in run config | Proposed; not a measured Nobitex fact unless separately verified |
| Spread | Use project default/configured research assumption; must be recorded | Proposed |
| Slippage | Use project default/configured research assumption; must be recorded | Proposed |
| Latency | Use project default/configured assumption; must be recorded | Proposed |
| Fixed bps assumption | 26 bps remains a frozen project assumption where referenced, not owner-derived/measured Nobitex cost | Existing governance constraint |

All costs must be visible in manifests/evaluation reports. Sensitivity must include break-even cost multiplier.

## 13. Primary outcome metric

**Primary (proposed):** mean net `R` per closed trade after all configured costs, from reconciled trade ledger.

Rationale: aligns with risk-normalized expectancy and existing evaluation/accounting artifacts. It is not a profitability guarantee.

## 14. Secondary metrics

- Trade count and closed-trade sufficiency.
- Net PnL / net return on capital (descriptive).
- Profit factor, win rate (descriptive, not sufficient alone).
- Max drawdown (engine/accounting-consistent).
- Tail metrics (CVaR/worst trade) where available.
- Cost sensitivity / break-even multiplier.
- Reconciliation status and provenance verification status.
- Baseline comparisons (buy-and-hold, random) under identical assumptions.

## 15. Minimum sample-size considerations

- This proposal does **not** claim the owner MME-derived minimum trade count is satisfied.
- Owner planning references remain: MME `0.10R`, α `0.05`, power `0.80`; `≈785` is illustrative only pending `σ`, `DE`, `p_exec`. 150-floor and 349 planning references remain historical/planning context only.
- Proposed interpretability floor for this first experiment: **>= 30 closed trades** before any descriptive directional reading; below that, outcome is `insufficient_evidence`.

All numeric floors above are **proposed design choices**, not approved sufficiency thresholds.

## 16. Risk and tail-risk considerations

- Single-trade loss, max drawdown, and tail loss must be reported.
- A positive mean net `R` with unacceptable tail behavior is not supportive evidence for deployment.
- No leverage/live execution assumptions are included.

## 17. Potential confounders and alternative explanations

1. **Trend-regime selection:** BTC/IRT 2021–2024 contains strong directional regimes; breakout may appear positive due to regime concentration.
2. **Cost underestimation:** Real execution costs/slippage/latency may exceed configured assumptions; break-even multiplier near 1.0 is fragile.
3. **Multiple testing / researcher choice:** Choosing Donchian after knowing common baseline behavior can bias interpretation.
4. **Data artifacts:** Gaps, symbol mapping, or survivorship/venue-specific data issues may distort results.

## 18. Lookahead, survivorship, and selection-bias risks

| Risk | Mitigation | Residual status |
| --- | --- | --- |
| Lookahead | Use engine's causal history slicing; verify no same-bar fill on signal; audit trade boundaries | Partially mitigated by design; execution not audited live |
| Survivorship | Single instrument BTC/IRT; still dependent on data-source completeness | Limitation |
| Selection bias | Pre-register fixed parameters; record rejected variants; use hypothesis workflow | Process control required |
| Multiple testing | Count this as first formal hypothesis; disclose any prior informal runs | Must be recorded honestly |

## 19. Proposed evaluation methodology

1. Create approved hypothesis record (draft -> ready_for_experiment) before execution.
2. After explicit authorization, run fixed-config development backtest through existing experiment pipeline.
3. Verify run manifest and dataset fingerprint.
4. Generate evaluation report and reconciliation.
5. Link experiment/run/report/manifest to hypothesis version.
6. Assess with transparent criteria; include alternative explanations and selection-bias disclosure.
7. Classify outcome as supporting/contradictory/mixed/inconclusive/insufficient/not_assessable.

No OOS/validation fold execution is proposed here.

## 20. Conditions for support, contradiction, or inconclusive outcome

| Outcome | Proposed condition |
| --- | --- |
| Supporting evidence (descriptive, non-deployable) | Reconciliation passed, provenance verified, >=30 closed trades, mean net R > 0, break-even cost multiplier > 1.2, no hard contradictions |
| Contradictory evidence | Mean net R <= 0, or break-even cost multiplier <= 1.0, or materially worse than random/flat baseline under same costs |
| Inconclusive | Mixed metrics, high sensitivity to costs, regime concentration, or unresolved confounders |
| Insufficient evidence | <30 closed trades, missing provenance, failed reconciliation, unavailable dataset verification |
| Not assessable | Missing required artifacts or blocked authorization/data access |

All thresholds are **proposed** and require owner/research approval before use.

## 21. Required authorization and approval steps

- Explicit owner authorization to create/run the first development-range experiment.
- Confirmation that proposed period is inside authorized development range and excludes reserved data.
- Approval of hypothesis text, fixed parameters, cost assumptions, and minimum interpretability criteria.
- Confirmation that no validation/OOS/Gate 2/Gate 5 action is implied.

## 22. Explicitly inaccessible until separately authorized

- Any reserved range data `[2024-07-01T00:00:00Z, 2026-09-01T00:00:00Z)`.
- Any validation/OOS partition execution, Gate 2, Gate 5.
- Any production/live/paper trading.
- Any data outside approved scope or requiring new credentials/access.

## 23. Capability/decision matrix

| Item | Classification |
| --- | --- |
| Donchian baseline strategy, backtest engine, accounting, evaluation, manifests, hypothesis records | Existing platform capability |
| Fixed development-range experiment run | Missing execution authorization / decision requiring approval |
| Runtime DB/data availability and provenance verification | Blocked by environment state in this audit; must be checked before run |
| Hypothesis-to-experiment pre-registration enforcement | Missing implementation / process control |
| Validation/OOS claims | Blocked by authorization; out of scope |
| Any profitability/robustness/deployment claim | Not allowed |

## 24. Recommendation

Proceed only after resolving critical blockers in the readiness audit, confirming environment/data readiness, and receiving explicit authorization. The first run, if authorized, should be treated as a controlled falsification attempt, not a search for a profitable strategy.
