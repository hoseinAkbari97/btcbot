# Stage 3AP — Hypothesis Comparison

**Stage:** 3AP  
**Purpose:** Compare economically distinct BTCUSDT spot strategy families before
implementation. Ranking is qualitative and does **not** use historical returns.  
**Frozen cost scenarios:** optimistic 34 bp, base 50 bp, conservative 96 bp per
round trip.  
**Data used for comparison:** repository metadata and schemas only; no candidate
performance was evaluated.

## 1. Required cost hurdle

For any hypothesis to justify further work, its gross edge per round trip must
clear the costs. The governing research thresholds are:

| Cost view | Round-trip cost | Role |
|---|---:|---|
| Optimistic | 34 bp | Best-case plausibility check |
| Base | 50 bp | Net-expectancy and CI gate |
| Conservative | 96 bp | Primary gross-edge point-estimate gate |

Minimum gross edge: **at least 96 bp per round trip** for the point estimate,
with the lower 95% confidence bound above **50 bp**, and positive net expectancy
at base cost. Breaking even at 34 bp is not sufficient.

## 2. Summary comparison

| ID | Family | Mechanism | Expected frequency | Expected holding | Turnover | Data | Main failure mode | Qualitative verdict |
|---|---|---|---|---:|---|---|---|---|
| H1 | Volatility compression → expansion | Volatility clustering; delayed repricing after quiet range | 20–40 RT/year | 3–15 days | 8–20× | 4h OHLCV; volume optional | False breaks, whipsaw | Credible but closer to rejected breakout family |
| H2 | Trend pullback continuation | Overreaction/liquidity demand inside an uptrend | 15–30 RT/year | 1–10 days | 5–12× | 4h OHLCV | Pullback becomes trend reversal; low hit rate | **Selected** |
| H3 | Regime-dependent exposure | Time-varying risk premia and volatility clustering | 4–12 rebalances/year | Weeks–months | 1–3× | Daily OHLCV | No standalone alpha; beta timing | Weak as standalone |
| H4 | Multi-timeframe momentum | Gradual information diffusion and herding | 15–30 RT/year | 3–15 days | 6–15× | 1d + 4h OHLCV | Complexity, correlated filters, overfitting | Plausible but not differentiated enough |
| H5 | Range mean reversion | Short-horizon overreaction in a range | 30–80 RT/year | Hours–3 days | 15–40× | 4h OHLCV | Costs dominate; long-only asymmetry | Weak on cost capacity |

“RT” means round trip. Frequency, holding and turnover are planning estimates,
not observed results.

### 2.1 Minimum gross edge required for each hypothesis

The per-trade cost hurdle is the same for every hypothesis; it is not adjusted
to make a strategy look feasible.

| ID | Minimum gross edge per RT | Lower 95% CI requirement | Plausible economic path? |
|---|---:|---:|---|
| H1 | 96 bp | > 50 bp | Plausible only if expansion capture survives false breaks |
| H2 | 96 bp | > 50 bp | Plausible: target geometry is typically ~4%, minimum 2% |
| H3 | 96 bp | > 50 bp | Weak: overlay has no standalone entry edge |
| H4 | 96 bp | > 50 bp | Plausible but unproven and complexity-heavy |
| H5 | 96 bp | > 50 bp | Weak: frequent small wins versus 50–96 bp costs |

“Plausible” is a qualitative judgment about mechanism and geometry, not a
historical result. Every hypothesis remains unverified.

## 3. Hypothesis H1 — Volatility compression → expansion

1. **Market inefficiency or behavioral mechanism.** Volatility clusters.
   Periods of unusually low realized range are followed by disproportionate
   expansion as delayed information, positioning and stop orders are released.
2. **Why it should exist in BTC.** BTC has strong volatility clustering,
   leveraged positioning and attention-driven flows. Quiet ranges can end
   abruptly when a catalyst or liquidity gap appears.
3. **Why it might persist after costs.** A successful expansion can produce a
   multi-percent move, easily larger than 96 bp. The question is whether enough
   expansions occur before false breaks consume the edge.
4. **Favourable conditions.** Prolonged low-volatility compression, rising
   volume, clear range boundaries, a catalyst or trend-aligned context.
5. **Unfavourable conditions.** Choppy ranges with repeated false breaks, sudden
   gaps, low liquidity, mean-reverting noise, and whipsaw around the boundary.
6. **Expected frequency.** 20–40 round trips/year, depending on the compression
   definition.
7. **Expected holding period.** 3–15 days.
8. **Expected turnover.** Roughly 8–20× annualized deployed notional, assuming
   moderate exposure.
9. **Data requirements.** 4h OHLCV is sufficient for a range/ATR compression
   measure. Volume and taker-buy imbalance are available and could confirm
   expansion, but are not required.
10. **Main reasons it could be wrong.** False breaks may dominate; compression
    may not predict direction; costs and stop-outs may consume the expansion;
    the mechanism overlaps the rejected breakout family; parameter choices for
    “compression” are easy to overfit.

**Cost feasibility:** plausible only if the average expansion capture exceeds
96 bp after false breaks. A compression filter does not by itself create edge.

**Why not selected:** it is a legitimate family, but it is closer to the
rejected Donchian breakout mechanism and shares its central failure mode. Stage
3AP is looking for a genuinely different bet.

## 4. Hypothesis H2 — Trend pullback continuation (selected)

1. **Market inefficiency or behavioral mechanism.** In an established uptrend,
   short-horizon selling pressure, stop cascades or liquidity demand can push
   price meaningfully below its recent high. When selling stops and a completed
   bar closes higher, the prior trend can resume toward the prior high. The
   strategy provides liquidity during the pullback and is paid if the trend
   continues.
2. **Why it should exist in BTC.** BTC trends persist at multi-day horizons,
   while short-horizon flows are noisy and can create abrupt pullbacks. Spot
   demand and trend-following flows can absorb those pullbacks over days.
3. **Why it might persist after costs.** A >=4% pullback followed by a target at
   the prior 30-bar high implies a winning gross move on the order of 4% before
   exact entry geometry. That is far above 96 bp. The edge depends on hit rate
   and loss size, not on the size of a winning move.
4. **Favourable conditions.** Sustained, orderly uptrends with positive
   medium-term slope; shallow pullbacks that recover; normal liquidity; moderate
   volatility.
5. **Unfavourable conditions.** Choppy range markets; abrupt regime breaks;
   pullbacks that continue into a downtrend; gap-through stops; prolonged bear
   markets; very low volatility where the 4% pullback rarely occurs.
6. **Expected frequency.** 15–30 round trips/year, planning estimate.
7. **Expected holding period.** 1–10 days (6–60 4h bars), with a 60-bar maximum.
8. **Expected turnover.** Roughly 5–12× annualized deployed notional.
9. **Data requirements.** 4h OHLCV; no additional data required for the core
   mechanism. Order-book/spread data would improve execution realism but are not
   available historically.
10. **Main reasons it could be wrong.** The stabilization bar may be noise; the
    trend filter may be late; pullbacks may be the start of reversals; the 2×ATR
    stop may be too tight or too wide; the strategy may be trend-following in
    disguise and fail in the same regimes as the rejected candidate; the sample
    may be too small to distinguish edge from luck.

**Cost feasibility:** the target geometry gives a credible path above 96 bp, but
this is an **unverified assumption**. The hit rate after the stabilization
filter is unknown.

**Why selected:** distinct entry mechanism, clear target geometry, simple
implementation, available data, and a plausible path to sufficient gross edge.

## 5. Hypothesis H3 — Regime-dependent exposure

1. **Market inefficiency or behavioral mechanism.** Expected returns and
   volatility vary by regime. Reducing exposure in high-volatility or bearish
   regimes and increasing it in favourable regimes can improve risk-adjusted
   outcomes.
2. **Why it should exist in BTC.** BTC exhibits volatility clustering and
   multi-month regime shifts. Risk premia and trend persistence are not constant.
3. **Why it might persist after costs.** Lower exposure in bad regimes reduces
   losses and turnover; however, the approach does not create a standalone
   entry edge.
4. **Favourable conditions.** Persistent, identifiable regimes with enough
   history to classify them without lookahead.
5. **Unfavourable conditions.** Regime shifts at turning points; whipsaw around
   the regime boundary; late classification; bull markets where de-risking
   causes severe underperformance.
6. **Expected frequency.** 4–12 exposure changes/year.
7. **Expected holding period.** Weeks to months.
8. **Expected turnover.** Roughly 1–3× annualized.
9. **Data requirements.** Daily OHLCV is sufficient for trend/volatility
   regime measures. No additional data required.
10. **Main reasons it could be wrong.** It is market timing/beta exposure, not
    alpha; it may underperform simple buy-and-hold; regime definitions are easy
    to fit after the fact; it needs an underlying strategy to modulate.

**Cost feasibility:** low turnover helps costs, but the approach must still beat
an exposure-matched buy-and-hold. Without a standalone alpha it is not a
credible candidate.

**Why not selected:** it is an overlay, not a complete strategy. It would need a
separate entry hypothesis, and its benchmark comparison is structurally
difficult.

## 6. Hypothesis H4 — Multi-timeframe momentum

1. **Market inefficiency or behavioral mechanism.** Information diffuses
   gradually across horizons. A daily uptrend plus a 4h trigger may capture
   persistent momentum while filtering short-term noise.
2. **Why it should exist in BTC.** Herding, slow-moving capital and partial
   information diffusion can create persistence across timeframes.
3. **Why it might persist after costs.** Fewer, higher-conviction entries can
   produce larger moves per trade, improving the gross-to-cost ratio.
4. **Favourable conditions.** Broad, persistent trends; alignment of daily and
   4h direction; normal liquidity.
5. **Unfavourable conditions.** Range markets; conflicting timeframes; late
   entries after the move; sudden reversals.
6. **Expected frequency.** 15–30 round trips/year.
7. **Expected holding period.** 3–15 days.
8. **Expected turnover.** Roughly 6–15× annualized.
9. **Data requirements.** Daily and 4h OHLCV; both available. No additional data
   required.
10. **Main reasons it could be wrong.** The second timeframe adds complexity and
    correlated filters; it may not add independent information; the design is
    prone to overfitting; it is not economically distinct from H2.

**Cost feasibility:** plausible if multi-timeframe confirmation raises the hit
rate enough to clear 96 bp. Unverified.

**Why not selected:** it is not sufficiently distinct from H2 and adds
complexity without an independent mechanism. The task explicitly warns against
indicator stacking.

## 7. Hypothesis H5 — Range mean reversion

1. **Market inefficiency or behavioral mechanism.** In a non-trending range,
   short-horizon overreaction pushes price below fair value; subsequent
   stabilization produces a bounce back toward the range midpoint.
2. **Why it should exist in BTC.** Liquidity shocks and forced selling can
   overshoot in the short run; spot buyers may absorb the dislocation.
3. **Why it might persist after costs.** Individual bounces may be only a few
   percent. With 50–96 bp round-trip costs, the strategy needs a high hit rate
   and low loss per failure.
4. **Favourable conditions.** Well-defined ranges; low trend; adequate
   liquidity; mean-reverting volatility.
5. **Unfavourable conditions.** Range breaks; trending markets; gap risk;
   high-volatility cascades; long-only inability to short the upper boundary.
6. **Expected frequency.** 30–80 round trips/year.
7. **Expected holding period.** Hours to 3 days.
8. **Expected turnover.** Roughly 15–40× annualized.
9. **Data requirements.** 4h or 1h OHLCV is sufficient; volume optional.
10. **Main reasons it could be wrong.** Costs dominate frequent small moves;
    long-only spot cannot express the short side; range identification is
    lagging; a single range break can erase many small wins.

**Cost feasibility:** weakest of the five. Frequent small wins are structurally
exposed to 50–96 bp costs.

**Why not selected:** poor cost capacity and long-only asymmetry.

## 8. Selection logic

The selection is based on:

1. **Mechanism distinctness:** H2 is not a Donchian breakout variant.
2. **Cost capacity:** H2's target geometry gives a multi-percent winning move,
   unlike H5.
3. **Complexity:** H2 uses one timeframe and a small fixed rule set, unlike H4.
4. **Standalone completeness:** H2 is a complete entry/exit hypothesis, unlike
   H3.
5. **Data feasibility:** H2 needs only the available 4h OHLCV.

No hypothesis is ranked by historical return. The selected candidate is
preregistered, not approved. Its edge is unproven and may fail.

## 9. Decision

**Selected:** `btcusdt_4h_trend_pullback_continuation_v1` (H2).

**Not selected:** H1, H3, H4, H5.

**Overall decision:** **READY FOR ISOLATED IMPLEMENTATION** — specification and
preregistration only. No historical evaluation, no production registration, no
LIVE trading, no test-period access.
