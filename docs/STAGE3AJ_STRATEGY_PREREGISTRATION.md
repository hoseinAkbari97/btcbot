# Stage 3AJ — Strategy Pre-Registration (Frozen)

**Status:** FROZEN PRE-REGISTRATION (research only; NOT implemented; NOT approved for LIVE)  
**Date:** 2026-12-15  
**Frozen at:** 2026-12-14T10:48:46Z (spec artifact timestamp; commit time is the VCS record)  
**Candidate:** `btcusdt_4h_donchian_55_20_trend_v1` (v1.0.0)  
**Depends on:** `docs/STAGE3AJ_COST_FEASIBILITY.md`, `docs/STAGE3AH_HISTORICAL_VALIDATION.md`, `docs/STAGE3AI_INDEPENDENT_AUDIT.md`  
**Machine-readable spec:** `docs/research/stage3aj/stage3aj_preregistration.json` (SHA-256 recorded in the JSON field `spec_sha256`)

## 0. Freeze statement

This document pre-registers **exactly one** candidate hypothesis and **exactly one** parameter configuration. It was written before any performance evaluation of this candidate. No parameter was selected by testing alternatives on historical data.

The following are prohibited after this freeze:
- changing entry/exit/risk/sizing/cost/split rules;
- adding indicators, filters, ML, GA, or automated search;
- tuning parameters because of any observed result;
- using the 2024 H1 quarantine or the 2024-07-01..2026-09-01 test period for selection;
- implementing/registering the candidate in production;
- promoting to LIVE.

Any change creates a **new hypothesis family** requiring a new untouched test period.

## 1. Candidate identity

| Field | Value |
|---|---|
| Name | `btcusdt_4h_donchian_55_20_trend_v1` |
| Version | 1.0.0 |
| Market / venue | BTCUSDT / Nobitex intended (Binance BTCUSDT file used as data proxy) |
| Timeframe | 4h |
| Direction | Long-only spot |
| Positions | 1 max, no pyramiding |
| Leverage / futures / shorting | none |
| Family size | 1 (one hypothesis, one configuration) |

## 2. Economic hypothesis (falsifiable)

**Hypothesis:** BTCUSDT exhibits time-series momentum at multi-day horizons. A 4h close above the prior 55 completed 4h-bar high (~9 calendar days) indicates supply absorption and positive expected drift over subsequent weeks. A slow breakout entry plus a 20-bar (~3.3 day) trailing exit holds winners long enough that a typical multi-percent move can pay ~0.96% round-trip conservative friction (BTCUSDT) while keeping turnover low (~8–15 round trips/year).

**Why this is economically plausible independent of backtest performance (mechanism):**
- Time-series momentum is a documented market effect (trend persistence / delayed information diffusion / behavioral anchoring). The rule does not claim this guarantees profit; it claims a measurable mechanism worth testing.
- Lower turnover directly attacks the Stage 3AI failure mode (cost 15–30x gross edge at 1h).
- A 4h bar reduces intraday noise relative to 1h while keeping enough samples for the 26-month test.
- No fixed profit target: Stage 3AI showed the 2R target sat above average favorable excursion and truncated winners.

**Why it can fail (a priori):**
- BTC can be mean-reverting/choppy at 4h; breakouts can whipsaw.
- The 55/20 rule is conventional, not Nobitex-specific; the edge may be zero.
- Long-only spot cannot profit in bear markets and may underperform exposure-matched buy-and-hold.
- Slippage/spread on Nobitex may exceed the conservative scenario.
- The 26-month test has limited power for small edges.

## 3. Exact rule (frozen)

### 3.1 Indicators (completed bars only; no lookahead)

- `upper_channel[t] = max(high[t-55] .. high[t-1])` (prior 55 completed bars, current bar excluded)
- `lower_channel[t] = min(low[t-20] .. low[t-1])` (prior 20 completed bars, current bar excluded)
- `TR[t] = max(high[t]-low[t], abs(high[t]-close[t-1]), abs(low[t]-close[t-1]))`
- `ATR20[t] = simple mean(TR[t-19] .. TR[t])` (20 completed bars, no Wilder smoothing)
- Warmup: no entry before 55 completed bars exist. No signal uses a future bar.

### 3.2 Entry

- Condition (evaluated at close of bar `t`): **flat** AND `close[t] > upper_channel[t]` AND `ATR20[t] > 0`.
- Order: market buy at **open of bar `t+1`** (1 bar latency).
- Skip if: already long, signal is on final bar, or sized notional < minimum.
- No same-bar re-entry after exit.

### 3.3 Exit

- **Signal exit:** long AND `close[t] < lower_channel[t]` -> market sell at open of `t+1`.
- **Hard stop:** `stop = entry_fill_price - 2 * ATR20[signal_bar]`. Fixed for the life of the trade (not trailed).
- **Stop activation:** active from the entry bar onward.
- **Stop fill:** if bar opens below stop, fill at open; else fill at stop. Both pay adverse cost concession. No stop guarantee.
- **End of data:** liquidate at final bar close; count as a trade.
- **No take-profit. No time exit. No trailing profit target.**

### 3.4 Position sizing / risk

| Parameter | Value |
|---|---:|
| Equity basis | mark-to-market equity at signal close (cash + position marked at close) |
| Risk fraction | 1.00% of equity |
| Stop distance | `2 * ATR20[signal_bar]` |
| Raw notional | `risk_amount * signal_close / stop_distance` |
| Notional cap | `min(raw_notional, 0.50 * equity, available_cash)` |
| Size | `notional / next_open_fill_price`, rounded down to venue lot size |
| Minimum notional | 10 USDT placeholder (verify venue min before implementation) |
| Max portfolio exposure | 50% |
| Max risk per trade | 1% of equity (actual risk reported; next-open gap can widen it) |
| Max open positions | 1 |
| Leverage | none |

### 3.5 Execution assumptions

| Assumption | Value |
|---|---|
| Signal timing | bar close |
| Fill timing | next 4h open |
| Latency | 1 bar (4h) |
| Order type | market/taker |
| Fee/spread/slippage/impact | per scenario (Section 5) |
| Partial fills | not modeled; full fill at modelled price |
| Gap-through stop | fill at open (worse than stop) |
| Kill switches | disabled in research test (reported separately if used in DEMO) |

## 4. Data / splits (and why 2024 H1 is forbidden)

### 4.1 Data

| Field | Value |
|---|---|
| File | `backend/data/datasets/BTCUSDT-4h-20210101-20260901.json` |
| SHA-256 | `35455c60128b536cfb44bdad0228655659aee0a916deda4f0a3eb30ccc24d0aa` |
| Bars | 12,414 (2021-01-01T00:00:00Z .. 2026-08-31T20:00:00Z) |
| Gaps / duplicates / invalid OHLC | 0 / 0 / 0 (complete 4h grid) |
| 1h companion | 49,642 bars, 14 missing in 7 gaps; DB source covers 2021-01-01..2024-06-30 only |
| DB status | 4h not ingested; historical DB source must not be edited; use immutable file or a new non-destructive source |

### 4.2 Splits

| Split | Start (UTC) | End (exclusive, UTC) | 4h bars | Role |
|---|---|---|---:|---|
| Development | 2021-01-01T00:00:00Z | 2023-01-01T00:00:00Z | 4,380 | design/stability diagnosis only |
| Validation | 2023-01-01T00:00:00Z | 2024-01-01T00:00:00Z | 2,190 | one validation look; no rule changes after |
| **Quarantine (FORBIDDEN)** | 2024-01-01T00:00:00Z | 2024-07-01T00:00:00Z | 1,092 | **Stage 3AH test period. Never used for selection, validation, or test.** |
| Test (untouched) | 2024-07-01T00:00:00Z | 2026-09-01T00:00:00Z | 4,752 | single final read after freeze + audit |

Walk-forward (selection, dev+val only): 2021H1, 2021H2, 2022H1, 2022H2, 2023H1, 2023H2 — report only, no rule changes.  
Walk-forward (test, descriptive only): 2024H2, 2025H1, 2025H2, 2026H1-to-2026-08-31.

**Untouched-test policy:** No test-period return/volatility/signal/trade/performance statistic was computed in Stage 3AJ. The test period may be read once, only after this spec is committed and the implementation passes an independent no-lookahead/accounting audit.

## 5. Cost scenarios (frozen)

Primary (BTCUSDT taker):

| Scenario | Fee/side | Half-spread | Slippage | Impact | Per side | Round trip |
|---|---:|---:|---:|---:|---:|---:|
| Optimistic | 13 bp | 2 bp | 2 bp | 0 bp | 17 bp | 34 bp |
| Base | 13 bp | 5 bp | 5 bp | 2 bp | 25 bp | 50 bp |
| Conservative | 13 bp | 15 bp | 15 bp | 5 bp | 48 bp | 96 bp |

Secondary stress only (BTCIRT market mismatch): base 74 bp RT, conservative 120 bp RT. Not the primary gate.

## 6. Expected frequency / capacity (planning assumptions, not forecasts)

| Quantity | Value |
|---|---:|
| Expected holding period | 2–8 weeks (right-skewed), no hard max |
| Round trips / year | 8–15 (planning midpoint 12) |
| Test round trips (planning) | ~26 over 26 months |
| Dev+val round trips (planning) | ~36 over 36 months |
| Average notional fraction | 30% (max 50%) |
| Annual cost drag, base (N=12,q=30%) | 1.80% of equity |
| Annual cost drag, conservative (N=12,q=30%) | 3.46% of equity |
| Gross return needed to break even (conservative) | 3.46%/year at planning point |

## 7. Evaluation protocol

### 7.1 Metrics

Portfolio: net/gross return, CAGR, annualized vol, Sharpe, Sortino, Calmar, max drawdown, exposure, average deployed capital, turnover, annual execution costs, cost drag, net return per unit deployed capital.  
Trade: round trips, win rate (Wilson 95%), profit factor, gross expectancy (bp/RT), net expectancy (R), average win/loss, payoff ratio, MFE/MAE (R), holding bars, exit-reason P&L, longest win/loss streaks.  
Robustness: dev/val/test, walk-forward folds, regime attribution, cost scenarios, top-1/top-3 concentration, ex-top-3 performance, dependence-treatment agreement.

### 7.2 Statistical treatment

- Primary: stationary block bootstrap of daily portfolio returns, mean block length 28 calendar days (168 4h bars), 10,000 resamples, seed 20240101.
- Secondary: episode-clustered bootstrap of trade R-multiples, cluster = calendar quarter of entry, 10,000 resamples, seed 20240101.
- Sensitivity: block lengths 14 and 56 days reported.
- Rule: both treatments must agree on sign and significance of net expectancy; disagreement = INCONCLUSIVE.
- No i.i.d. trade t-test as primary decision rule.

### 7.3 Benchmarks

1. **Cash**: 0%.
2. **Buy-and-hold BTCUSDT**: 100% spot, same data/costs/liquidation.
3. **Exposure-matched buy-and-hold**: B&H scaled to candidate average deployed capital; uninvested remainder earns 0%; costs scaled.
4. **Volatility-matched buy-and-hold**: B&H scaled to candidate realized vol, capped at 100%, no leverage (diagnostic only).

Comparisons report both portfolio-level and deployed-capital-normalized performance. Unlevered candidate vs levered benchmark is forbidden.

## 8. Success / failure / inconclusive (frozen)

### Pass (all required)
A1 data/audit clean; A2 >=15 test & >=25 dev+val round trips; A3 gross expectancy >=96 bp/RT (test); A4 lower 95% CI gross >=50 bp/RT (test); A5 net expectancy >0 and lower 95% CI >0 at base; A6 net return >0 at base and conservative; A7 max DD <=40%; A8 risk limits respected; A9 beats cash and exposure-matched B&H (net); A10 dependence methods agree; A11 no single trade >50% gross wins; A12 >=2/4 test folds non-negative and no fold >75% net P&L; A13 cost monotonicity; A14 independent audit reproduced.

### Fail (any)
F1 gross edge CI lower bound <=50 bp/RT; F2 net expectancy <=0 at conservative; F3 net return <=0 at base; F4 fails to beat exposure-matched B&H; F5 <15 test round trips; F6 one trade >50% gross wins; F7 dependence disagreement; F8 positive only in one fold/regime; F9 lookahead/data/accounting/execution violation; F10 any post-validation rule/parameter change.

### Inconclusive
Insufficient trades, dependence disagreement, or unresolved audit/data issue. Inconclusive = no LIVE, no edge claim.

## 9. Implementation gate (what must happen before coding)

1. Independent review of this spec.
2. Implement candidate in an isolated path (no production registration, no existing-strategy edits).
3. Independent no-lookahead/accounting/fill/fee/stop audit.
4. Data integrity gate on the exact file hash.
5. Freeze implementation commit hash.
6. Run dev+val (allowed) and record; do **not** revise rules.
7. Run test once; publish regardless of outcome.
8. Independent audit of results before any promotion discussion.

## 10. Decision statement

This candidate is **economically plausible but unproven**. It passes the *a priori* plausibility screen (move size >> cost hurdle; turnover low enough) but has zero empirical edge evidence in this project. The only acceptable next evidence is a single pre-registered test read under this protocol.
