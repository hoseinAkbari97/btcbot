# Stage 3AO — Research Retrospective

**Stage:** 3AO  
**Candidate:** `btcusdt_4h_donchian_55_20_trend_v1` (REJECTED)  
**Data used:** authorized development (2021–2022) and validation (2023) results
only. Quarantine and untouched test not used.

## 1. Observed facts: development vs validation divergence

### Development (2021-01-01 → 2023-01-01)

- 32 base-cost round trips (34 conservative): 9 wins / 23 losses, 28.1% win rate.
- 18 stop-loss exits, 14 channel exits; average holding 31.7 bars (126.9 h).
- Gross expectancy **-32.83 bp** per trade; net expectancy **-0.2309 R**;
  base net return **-7.46%** (optimistic -6.56%, conservative -12.58%).
- Top-3 net winners sum +99.72 USDT; excluding them, net PnL is **-174.35 USDT**.
- Top-1 gross-win share 39.41%; top-3 gross-win share 71.37%.
- Four folds: one positive (+37.36 in 2021H2), three negative; stability FAIL.
- Authorized market context: BTC close fell from 29,278 to 16,542
  (-43.50%), maximum close-to-close drawdown 77.0%, annualized realized 4h
  volatility ~75.4%. Full buy-and-hold net return -43.09% (base).

### Validation (2023-01-01 → 2024-01-01)

- 13 round trips: 6 wins / 7 losses, 46.2% win rate.
- 6 stop-loss exits, 7 channel exits; average holding 52.2 bars (208.9 h).
- Gross expectancy **+496.40 bp**; net expectancy **+1.9231 R**; base net return
  **+26.54%** (optimistic +27.40%, conservative +24.10%).
- Largest net winners: +150.44, +81.61, +50.27 USDT; top-3 net winners sum
  **+282.32**, exceeding total net PnL of **+265.38**. Excluding top-3, net PnL
  is **-16.94 USDT**.
- Top-1 gross-win share 41.88%; top-3 gross-win share **79.36%**.
- Four folds: three positive, one slightly negative (-7.36); max fold share
  61.07%; stability PASS.
- Authorized market context: BTC close rose from 16,533 to 42,284 (+155.75%),
  maximum close-to-close drawdown 21.2%, annualized realized 4h volatility ~42.0%.
  Full buy-and-hold net return +154.34% (base).
- Entry clusters: only 4 calendar quarters (3/3/2/5 trades).

## 2. Concentrated winners and regime dependence (facts + explicit hypotheses)

**Facts:**

- Validation's positive net result depends on three trades; the remaining ten
  trades collectively lost 16.94 USDT. One trade (opened 2023-01-10, held 120
  bars, net +150.44 USDT) is larger than half the period's total net PnL.
- Validation has a net-positive first half (+193.63 USDT, 6 trades) and a
  net-positive second half (+71.75 USDT, 7 trades), so it is not confined to one
  calendar half-year; however each half relies heavily on one or a few large
  winners.
- The two periods differ markedly in observed market behavior: development was
  a high-volatility drawdown/bear regime; validation was a lower-volatility
  sustained up-trend with a much smaller buy-and-hold drawdown.
- Development's failures are broad: many small stop-outs near -1R, negative
  gross expectancy before costs, and failure to beat cash or exposure-matched
  buy-and-hold.

**Hypotheses (not proven causal):**

- A 4h Donchian 55/20 breakout system with a 2×ATR fixed stop may be prone to
  whipsaw and stop-outs in choppy, high-volatility range/downtrend conditions
  like development, and may earn most of its return from a few sustained trend
  runs like those in validation.
- The divergence is consistent with regime sensitivity plus a small sample:
  validation's three large winners could be the right tail of a low-win-rate
  trend-following payoff, or could be lucky draws from a distribution whose
  true expectation is near zero or negative.
- With 13 validation trades in only 4 entry-quarter clusters and R-multiples up
  to ~15, statistical uncertainty is too large to distinguish these hypotheses.
  The validation CI for net expectancy is [+0.22, +4.23] R and for gross edge
  [+86, +1042] bp; wide intervals and few clusters mean the point estimate is
  not reliable evidence of a durable edge.

## 3. What did the candidate teach us?

1. **Gross signal quality is the primary weakness, not only costs.** Development
   gross expectancy was already negative (-32.83 bp) before any fees or
   slippage; costs widened the loss but did not create it. In validation, base
   costs consumed 10.8% of gross profit, leaving a positive result, but that
   result rests on three trades.
2. **Trading frequency/costs matter but are secondary here.** Annualized
   turnover was modest (~4.1x development, ~6.3x validation) and average
   exposure low (6.2% / 15.1%). Costs were 4.1% / 3.2% of initial capital over
   the respective periods. Lowering costs alone would not turn development's
   negative gross edge into a pass.
3. **The sample was not adequate to estimate edge reliably.** 32 development
   trades and 13 validation trades are too few, and the tail-heavy distribution
   (R-multiples up to ~15) makes the true expectancy interval very wide.
   Validation is below the preregistered 15-trade floor and has only 4
   quarter clusters; the apparent edge is driven by 3 of 13 trades.
4. **Concentration is a structural characteristic.** In both periods top-3
   gross winners account for 71–79% of gross winning PnL. Any future trend
   candidate must be evaluated with enough independent episodes to estimate this
   tail-dependent payoff, and must accept that small-sample validation is
   unreliable.
5. **Regime dependence is plausible and must be preregistered.** Development
   (bear/high-vol) and validation (bull/lower-vol) acted very differently. A
   future protocol should include a priori regime definitions and enough
   preregistered data to cover multiple regimes, rather than explaining
   divergence after the fact.

## 4. Assumptions in the current specification deserving further research

These are hypothesis-level research questions, not parameter changes to this
candidate:

- Whether a breakout edge exists on 4h BTCUSDT at all after realistic costs, and
  whether a 55-bar channel captures persistent trends or mostly false breaks.
- How fixed stop distance (2×ATR) interacts with breakout noise and win rate;
  whether the payoff is too dependent on rare outlier trends to be estimable
  with ~15–30 trades per period.
- Cost/liquidity realism: the frozen 34/50/96 bp scenarios are estimates; actual
  Nobitex spread/depth and historical fee tiers are unmeasured.
- Data/venue proxy: the candidate was evaluated on a Binance-style BTCUSDT 4h
  proxy, not actual Nobitex execution; this assumption deserves separate data
  feasibility work.
- Exposure sizing: low average exposure means portfolio return is dominated by
  cash; future protocols should keep reporting exposure-matched benchmarks and
  not infer superiority from lower drawdown.
- Whether the evaluation design itself needs more independent episodes (longer
  history, multiple preregistered cohorts, or portfolio-level hypothesis) before
  spending a one-time untouched test.

## 5. What a future candidate should improve (hypothesis level)

Any future candidate must have its own preregistration and independent
evaluation protocol before any performance evaluation; no parameter optimization
or sweeps of the rejected candidate are proposed. Desirable properties:

- a preregistered economic rationale with gross edge comfortably above
  conservative costs before costs are applied;
- a design whose edge does not depend on a handful of extreme winners, or a
  sample size/power plan matched to its actual payoff distribution and
  dependence structure;
- explicit regime coverage and robustness requirements across development and
  validation, with no post-hoc reinterpretation;
- realistic venue/cost validation and exposure-aware benchmark comparison;
- sufficient trade/episode counts for dependence-aware inference before any
  untouched test authorization is considered.

## 6. Uncertainty and limits

- Sustained conclusions: development failed preregistered economic gates;
  validation is below the trade floor and highly concentrated; the candidate is
  rejected; the G8 issue is diagnostic only.
- Uncertain / unproven: whether the validation winners reflect real trend edge
  or random tail draws; whether a breakout approach can be viable on this venue;
  the true market-regime sensitivity; actual Nobitex execution costs.
- No causal claim is made from a single path of 32 and 13 trades. The quarantine
  and untouched test periods were not used and remain unused.
