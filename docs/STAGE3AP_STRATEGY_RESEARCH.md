# Stage 3AP — New Strategy Research and Hypothesis Preregistration

**Stage:** 3AP — Research design only (no implementation, no performance evaluation)  
**Date:** 2026-12-16  
**Previous candidate:** `btcusdt_4h_donchian_55_20_trend_v1` — **PERMANENTLY REJECTED**  
**Previous closure commit:** `11338417adca3949a4175d945121d51bd39e0caf`  
**Quarantine or untouched-test data used:** NO  
**Historical candidate evaluation in this stage:** NONE

## 1. Scope and constraints

This stage starts a new research cycle after the formal closure of the Donchian
candidate. The rejected candidate is not rescued, optimized, repackaged, or
retested. No parameter sweep, optimization, machine learning, or historical
strategy evaluation was performed.

The work here is limited to:

1. verifying the prior research state and permanent rejection;
2. extracting demonstrated lessons from Stage 3AN/3AO;
3. specifying economically distinct strategy hypotheses;
4. checking the cost hurdle and data feasibility;
5. selecting at most one hypothesis on qualitative economic grounds;
6. freezing a complete preregistration before any implementation.

No forbidden period was loaded, inspected, or evaluated. The untouched test
remains untouched and is not authorized.

## 2. Verification of the previous research state

Verified before writing this stage:

- repository branch `main`, clean working tree, synchronized with `origin/main`;
- Stage 3AO closure commit `11338417adca3949a4175d945121d51bd39e0caf` present;
- Stage 3AN decision **REJECT CANDIDATE** recorded;
- Stage 3AO decision **RESEARCH CLOSED — CANDIDATE REJECTED** recorded;
- frozen Stage 3AL candidate, Stage 3AM harness, Stage 3AJ specification and
  dataset hashes unchanged;
- existing DEMO bots, portfolios, positions, orders and production strategies
  untouched.

The previous candidate is therefore treated as permanently rejected. Its
research artifacts are preserved unmodified.

## 3. What Stage 3AN/3AO actually demonstrated

### 3.1 Demonstrated facts

1. **Development had negative gross edge before costs.** Base gross expectancy
   was `-32.83 bp` per round trip (optimistic `-37.35 bp`, conservative
   `-49.77 bp`). Costs widened the loss but did not create it. Net return was
   `-7.46%` base, `-6.56%` optimistic, `-12.58%` conservative.
2. **Development failed six hard gates.** G3, G4, G5, G6, G9 and G12 failed
   under the frozen criteria. Its four folds were
   `[-70.73, +37.36, -5.54, -35.73]`: only one of four was non-negative.
3. **Validation was statistically inadmissible.** It produced 13 round trips,
   below the 15-trade per-period floor, from only four entry-quarter clusters.
   Positive point estimates cannot convert an inadmissible sample into a pass.
4. **Validation profit was highly concentrated.** Three winners totalled
   `+282.32 USDT` against total net PnL of `+265.38 USDT`; excluding those three,
   the other ten trades netted `-16.94 USDT`. Top-3 gross-win share was
   `79.36%`.
5. **Uncertainty was wide.** Base gross-edge CI was `[+86.39, +1041.68] bp` and
   net-expectancy CI was `[+0.2162, +4.2342] R`. A 13-trade, four-cluster sample
   cannot distinguish durable edge from a few tail draws.
6. **The two periods behaved very differently.** Development was a
   high-volatility bear/drawdown regime (BTC close `-43.50%`, maximum
   close-to-close drawdown `77.0%`); validation was a lower-volatility up-trend
   (BTC close `+155.75%`, maximum drawdown `21.2%`). Development and validation
   results had opposite signs.
7. **The `_risk_limits_ok` defect was diagnostic only.** The frozen harness
   compared exposure with 50% of fixed initial equity, not 50% of signal-close
   equity. The candidate itself respected the frozen sizing rules (maximum
   exposure `49.999973%` of signal equity, maximum entry risk `0.9996%`).
   Published performance, accounting and the rejection were unaffected.
8. **The available data are limited.** Only BTCUSDT OHLCV-derived data for
   authorized periods were used. There are no historical order-book, spread,
   funding, open-interest, liquidation or venue-specific fill data.

### 3.2 Hypotheses, not demonstrated facts

The following are plausible interpretations, not proven causal claims:

- The Donchian system may have been poorly matched to choppy, high-volatility
  bear/range conditions and may have depended on a few sustained trend runs.
- Its negative development gross edge may reflect false breakouts rather than
  costs alone.
- The validation result may be the right tail of a low-win-rate trend-following
  payoff, or may be luck from a near-zero true edge.
- The apparent regime difference may be a real structural dependence or a
  small-sample artifact.

Stage 3AO did not establish which interpretation is true. Stage 3AP therefore
does not use the rejected candidate's returns to rank new hypotheses.

## 4. Lessons that constrain the new research

1. **A new candidate needs gross edge before costs.** Cost reduction alone
   cannot rescue a negative gross signal. The cost framework remains at
   34 bp / 50 bp / 96 bp per round trip.
2. **Lower turnover is not automatically better.** Lower frequency reduces
   cost drag but also reduces sample size. A low-turnover strategy still needs
   enough gross edge per round trip to clear the hurdle and enough independent
   episodes to estimate it.
3. **Sample-size adequacy must be designed, not assumed.** The previous
   15-trade floor was not proof of adequacy. The new design uses higher
   admissibility and PASS thresholds and treats insufficient power as
   INCONCLUSIVE.
4. **Concentration must be measured and limited.** Top-1 and top-3 gross-win
   shares, ex-top-3 PnL, and fold concentration are mandatory.
5. **Regime dependence must be acknowledged in advance.** The design must
   report regime behavior without post-hoc rule changes.
6. **Benchmarks must be exposure-aware.** Beating cash is not enough; the
   candidate must be compared with an exposure-matched BTC buy-and-hold.
7. **Data limitations must be stated honestly.** The repository has OHLCV, not
   order-book or venue execution data. Cost scenarios are estimates.

## 5. Strategy families investigated

Five economically distinct families were considered. Details and the full
comparison are in `STAGE3AP_HYPOTHESIS_COMPARISON.md`.

| ID | Family | Core mechanism | Why it is distinct |
|---|---|---|---|
| H1 | Volatility compression → expansion | Volatility clustering and delayed repricing after a quiet range | Trades expansion, not a fixed channel breakout |
| H2 | Trend pullback continuation | Short-horizon overreaction/liquidity demand inside an established uptrend | Buys a completed stabilization after a 4% pullback; not a breakout |
| H3 | Regime-dependent exposure | Time-varying risk premia and volatility clustering | Adjusts exposure to regime rather than generating entries from a pattern |
| H4 | Multi-timeframe momentum | Gradual information diffusion and herding across horizons | Requires alignment of daily trend and 4h trigger |
| H5 | Range mean reversion | Short-horizon overreaction in a non-trending range | Buys weakness in a range; opposite regime assumption to trend continuation |

These are not Donchian lookback variants and do not add indicators to the
rejected strategy. They differ in the market mechanism they attempt to
monetize.

## 6. Cost hurdle and economic feasibility

The frozen minimum hurdle is **96 bp gross edge per round trip** at the
conservative cost, with the lower 95% confidence bound above **50 bp** (base
cost), and positive net expectancy after base cost. These are gate thresholds,
not suggestions.

For every hypothesis the minimum gross move must exceed the round-trip cost:

- optimistic: `> 34 bp`;
- base: `> 50 bp`;
- conservative: `> 96 bp`;
- governing research gate: point estimate `>= 96 bp`, lower CI `> 50 bp`.

A strategy that only breaks even at 34 bp is not economically interesting
because the base and conservative scenarios are part of the decision.

Qualitative feasibility:

- **H1:** a compression breakout can produce multi-percent moves, but false
  breaks are frequent and the edge must survive repeated stop-outs. Plausible
  only if expansion follows compression often enough. **Unverified.**
- **H2:** the 4% pullback and prior-high target imply a gross target move of
  roughly 4% before exact entry/target geometry. That is well above 96 bp *if*
  the target is reached often enough. The open question is hit rate and loss
  size, not the size of a winning move. **Plausible but unverified.**
- **H3:** regime overlays can reduce drawdown and cost drag, but they are not a
  standalone source of alpha. Without an underlying edge they mostly change
  beta exposure. **Weak as a standalone candidate.**
- **H4:** multi-timeframe confirmation may improve hit rate, but it adds
  complexity and correlated filters; the mechanism is not independent of H2.
  **Plausible but complexity-heavy.**
- **H5:** range mean reversion needs a high hit rate because each winning move
  is small relative to 50–96 bp costs. Long-only spot also cannot short
  breakdowns. **Weak on cost capacity.**

No hypothesis is declared feasible on the basis of historical returns. The
selection in Section 7 is based on mechanism, cost capacity and data
feasibility only.

## 7. Selection

**Selected hypothesis: H2 — trend pullback continuation.**

Selected candidate name: `btcusdt_4h_trend_pullback_continuation_v1`.

Reasons:

1. It is genuinely different from the rejected Donchian breakout: it buys a
   stabilization after a pullback inside an uptrend rather than buying a new
   high.
2. It has a clear, falsifiable economic mechanism: short-horizon overreaction
   and liquidity demand inside a persistent trend.
3. Its target geometry (prior 30-bar high after a >=4% pullback) gives a
   winning trade a gross move large enough to clear the 96 bp conservative
   hurdle, unlike strategies whose typical winning move is only a few tens of
   basis points.
4. It requires only 4h OHLCV, which is available and gap-free in the authorized
   periods.
5. Its expected frequency (roughly 15–30 round trips/year) can plausibly
   produce enough observations across three authorized years, subject to the
   statistical caveats in the preregistration.
6. It is simple enough to implement deterministically without indicator
   stacking.

It is not selected because it is expected to be profitable. Its edge is
explicitly unproven, and the preregistration defines the conditions under
which it would be rejected or declared inconclusive.

## 8. Why the alternatives were not selected

- **H1** is closer to the rejected breakout family and shares its false-break
  failure mode. It is a legitimate research direction but a weaker
  differentiation bet.
- **H3** is an exposure overlay, not a standalone entry hypothesis. It would
  need a separate alpha to modulate.
- **H4** adds a second timeframe and correlated confirmation without an
  independent economic mechanism. It increases complexity and data-mining
  risk.
- **H5** has the weakest cost capacity: frequent small mean-reversion profits
  are structurally exposed to 50–96 bp round-trip costs, and long-only spot
  cannot express the short side of a range break.

This ranking is qualitative. No historical return was used.

## 9. What this stage does not authorize

- No implementation.
- No historical performance evaluation.
- No parameter sweep, optimization or machine learning.
- No production/DEMO registration.
- No LIVE trading.
- No access to quarantine or untouched-test periods.
- No claim that the selected strategy is profitable or likely to pass.

The preregistration is a frozen research plan, not an approval. Explicit
authorization is required before implementation or any performance test.

## 10. Deliverables

- `docs/STAGE3AP_STRATEGY_RESEARCH.md` (this document)
- `docs/STAGE3AP_HYPOTHESIS_COMPARISON.md`
- `docs/STAGE3AP_DATA_FEASIBILITY.md`
- `docs/STAGE3AP_SELECTED_STRATEGY_SPEC.md`
- `docs/STAGE3AP_PREREGISTRATION.md`
- `docs/research/stage3ap/preregistration.json`
- `docs/STAGE3AP_RESEARCH_DECISION.md`

**Decision: READY FOR ISOLATED IMPLEMENTATION** — specification only; no
authorization for historical evaluation or deployment.
