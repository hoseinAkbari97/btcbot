# Stage 3AP — Research Decision

**Stage:** 3AP  
**Date:** 2026-12-16  
**Previous candidate:** `btcusdt_4h_donchian_55_20_trend_v1` — permanently rejected  
**Selected candidate:** `btcusdt_4h_trend_pullback_continuation_v1`  
**Version:** 1.0.0  
**Preregistration JSON SHA-256:** `a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484`  
**Historical evaluation performed:** NO  
**Quarantine/untouched test used:** NO

## 1. Decision

**READY FOR ISOLATED IMPLEMENTATION.**

This decision means the selected hypothesis has a coherent economic mechanism,
fits the available data, has a plausible path to clearing the 96 bp conservative
cost hurdle, and is specified precisely enough to implement without
interpretation. It does **not** mean the strategy is approved for historical
evaluation, production registration, DEMO trading, or LIVE trading. Those
require separate explicit authorization.

A NO-GO was considered. It was not chosen because H2 has a credible, falsifiable
mechanism and a target geometry that can plausibly exceed the cost hurdle. The
hypothesis may still fail; the preregistration defines rejection and
INCONCLUSIVE conditions in advance.

## 2. Why H2 was selected over the alternatives

Selection used qualitative economic reasoning and data feasibility, not
historical returns.

| Alternative | Why not selected |
|---|---|
| H1 Volatility compression → expansion | Legitimate, but closer to the rejected breakout family and shares its false-break failure mode. Weaker differentiation. |
| H3 Regime-dependent exposure | An overlay, not a standalone entry hypothesis. Without an underlying alpha it is mostly beta timing and hard to justify against an exposure-matched benchmark. |
| H4 Multi-timeframe momentum | Adds a second timeframe and correlated confirmation without an independent mechanism. More complexity and overfitting risk; not sufficiently distinct from H2. |
| H5 Range mean reversion | Frequent small wins are structurally exposed to 50–96 bp costs, and long-only spot cannot express the short side of a range break. Weakest cost capacity. |

H2 was selected because:

1. Its entry is a completed stabilization after a >=4% pullback inside a
   positive-slope uptrend, not a new-high breakout. It is a genuinely different
   bet from the rejected Donchian candidate.
2. Its target is the prior 30-bar high, so a winning trade's gross move is
   typically about 4% and at least 2% by the execution check. That is well above
   the 96 bp conservative cost.
3. It requires only 4h OHLCV, which is available and gap-free in the authorized
   periods.
4. It is simple enough to implement deterministically with no indicator
   stacking.
5. Its expected frequency (15–30 round trips/year) gives a plausible path to
   the preregistered sample thresholds across three authorized years, though
   adequacy is not guaranteed.

The central risk is that the stabilization bar is noise and the pullback is a
reversal. The strategy may fail in the same regimes as the rejected candidate.
That is why it is preregistered rather than assumed viable.

## 3. Demonstrated facts vs hypotheses

### Demonstrated facts from Stage 3AN/3AO

- The rejected candidate had negative development gross expectancy
  (`-32.83 bp` base) and negative net returns under all three cost scenarios.
- Development failed G3, G4, G5, G6, G9 and G12.
- Validation had 13 trades (below the 15-trade floor), four entry-quarter
  clusters, and 79.36% top-3 gross-win concentration.
- Three validation winners totalled `+282.32 USDT`; the other ten trades netted
  `-16.94 USDT`.
- The `_risk_limits_ok` defect was diagnostic only and did not affect
  accounting, performance or the rejection.
- The two periods had opposite signs and very different market conditions.

### Hypotheses, not facts

- H2's stabilization filter may identify genuine seller exhaustion.
- The 4% pullback may be an overreaction that mean-reverts toward the prior
  high often enough to cover stops and costs.
- The edge may persist in BTC because of trend persistence and short-horizon
  liquidity demand.
- The strategy may be regime-dependent and fail outside orderly uptrends.

None of these is proven. The evaluation design exists to test them.

## 4. Cost and data feasibility

- The frozen cost hurdle is 96 bp gross per round trip, with the lower 95% CI
  above 50 bp and positive net expectancy at base cost.
- H2's target geometry gives a gross winning move of roughly 4% (minimum 2% by
  the execution check), which can clear 96 bp if hit often enough.
- The open question is hit rate and loss size, not the size of a winning move.
- Only 4h OHLCV is required; it is available and gap-free.
- No order-book, spread, funding, open-interest or liquidation data are
  available. The cost scenarios handle execution uncertainty; they do not
  pretend venue fills are observed.
- Additional data acquisition is not required before isolated implementation.
  It may be justified later if the candidate survives evaluation and execution
  realism becomes the remaining question.

## 5. Statistical adequacy

The previous 15-trade floor is explicitly not treated as proof of adequacy.

The new design requires:

- at least 40 total dev+val trades and 15 validation trades just to be
  admissible;
- at least 60 total, 20 validation and 8 entry quarters to be PASS-eligible;
- otherwise the result is INCONCLUSIVE, even with a positive point estimate.

Power is uncertain. Detecting 0.5R at sigma 1.5R needs roughly 71 trades;
0.75R about 32; 1.0R about 18. The true sigma is unknown. The design accepts
that a small edge may be undetectable and will be declared INCONCLUSIVE rather
than falsely approved.

## 6. What is frozen

- Strategy name and version.
- Exact entry, exit, stop, target, sizing and execution rules.
- All fixed parameters.
- Cost scenarios 34/50/96 bp.
- Data requirements and dataset hashes.
- Development and validation periods, warm-up and chronological separation.
- Statistical methods, seeds, sample thresholds and gates.
- INCONCLUSIVE and invalidation conditions.

The machine-readable JSON is the authoritative freeze. Any change requires a
new versioned preregistration and a documented reason. No change may be made
after observing results.

## 7. Authorization and next step

This stage does **not** authorize:

- implementation;
- historical performance evaluation;
- parameter sweeps, optimization or machine learning;
- production or DEMO registration;
- LIVE trading;
- quarantine or untouched-test access.

The next step, if authorized, is an **isolated implementation** of the frozen
specification with deterministic unit tests, lookahead protection, and a
reproducible harness. Performance evaluation remains a separate authorization.

## 8. Final decision

**READY FOR ISOLATED IMPLEMENTATION**

The selected hypothesis is credible enough to implement, but unproven. It is
not approved for historical evaluation or deployment. The untouched test
remains untouched and unauthorized.

## 9. Deliverables

- `docs/STAGE3AP_STRATEGY_RESEARCH.md`
- `docs/STAGE3AP_HYPOTHESIS_COMPARISON.md`
- `docs/STAGE3AP_DATA_FEASIBILITY.md`
- `docs/STAGE3AP_SELECTED_STRATEGY_SPEC.md`
- `docs/STAGE3AP_PREREGISTRATION.md`
- `docs/research/stage3ap/preregistration.json`
- `docs/STAGE3AP_RESEARCH_DECISION.md`
