# Stage 3AH — Historical Validation of the Three DEMO Strategies

**Status: COMPLETED — NEGATIVE RESULT**

**Evaluated:** 2026-12-14  
**Harness code commit:** `3e097f1` (`feat(backtest): harden stage 3AH historical evaluation harness`)  
**Market:** BTCUSDT, 1-hour candles  
**Strategies:** Donchian breakout, MA trend, mean reversion — the three DEMO competition bots  
**Decision:** do not promote these configurations to LIVE; keep them in DEMO only.

---

## 1. Executive summary

All three DEMO strategies lost money after realistic costs on the untouched
2024 H1 test split, and all three lost over the full 2021-01-01 → 2024-07-01
authorized development interval. The only positive evaluation split for any
strategy was mean reversion in validation (+0.93% net), and its mean net R
confidence interval includes zero, so it is not evidence of an edge.

The loss is driven by cost, not by a gross-signal collapse. On the full
interval the strategies' gross returns were roughly flat (+4.1%, −5.0%, +2.5%),
but baseline costs consumed 59.7%, 86.5% and 76.5% of the 1,000 USDT starting
capital respectively. Even the frictionless runs produced only +0.59%, −0.53%
and +13.13%; three and a half years of trading did not beat holding BTC.

Buy-and-hold returned +115.15% net over the same full interval and +46.87% in
the test split, with cost drag below 1% of initial capital. It did so with a
much larger drawdown (−77.20%), which is why it is a benchmark rather than a
recommendation, but every strategy failed to beat it on both return and
risk-adjusted return.

Walk-forward results are consistent with the split results: Donchian was
negative in 7 of 7 half-year windows, MA trend in 7 of 7, mean reversion in 6 of
7. The bootstrap mean net R interval is entirely below zero for all three
strategies on the full interval and on the test split.

No parameter was changed, no strategy was added, and no DEMO position or
configuration was modified.

### Headline table

| Period | Bars | Donchian net (gross) | MA trend net (gross) | Mean reversion net (gross) | Buy & hold net (gross) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Development 2021-01-01 → 2023-01-01 | 17,507 | −41.52% (+0.43%) | −82.78% (−7.54%) | −70.85% (−2.66%) | −43.30% (−42.81%) |
| Validation 2023-01-01 → 2024-01-01 | 8,759 | −12.40% (+7.76%) | −35.49% (+13.19%) | **+0.93%** (+14.84%) | +154.22% (+155.32%) |
| Test 2024-01-01 → 2024-07-01 | 4,368 | −13.35% (−1.60%) | −23.60% (+2.00%) | −12.76% (+1.32%) | +46.87% (+47.64%) |
| Full 2021-01-01 → 2024-07-01 | 30,634 | −55.55% (+4.13%) | −91.51% (−5.05%) | −73.94% (+2.55%) | +115.15% (+116.13%) |

`gross` adds realized fees, spread and slippage back to the realized net path;
it is not a separate frictionless run. See §6.3 for that distinction.

---

## 2. Scope, guardrails and what was frozen

The evaluation was constrained to the following:

- **DEMO only.** LIVE trading was not enabled and is not part of this work.
- **No leverage, futures, shorting or funding.** The engine is long-only spot.
- **No new strategies.** The three production implementations already running
  the DEMO competition bots were loaded through the same adapter the DEMO
  runner uses.
- **No tuning, feature search, ML, GA or parameter optimisation.** The
  parameters below were read from `trading_bot_instances` before the run and
  frozen for every period.
- **No cherry-picking.** Development, validation, test and full-interval results
  are all reported, including the losing windows.
- **No DEMO state changes.** The evaluation only read bot configuration; it did
  not start, stop, reconfigure or trade any bot.
- **No destructive database work.** No migrations, cleanup, volume removal or
  pruning were performed.

The backend was not running during the evaluation, so the persisted DEMO bots
were in `STOPPING` status at read time. Their strategy, risk and execution
configurations were still readable and matched the frozen snapshot exactly
(`differences: []`). The status is a runtime fact, not a configuration drift.

### Frozen strategy parameters

| Public name | Implementation | Parameters | Source SHA-256 (first 12) |
| --- | --- | --- | --- |
| `donchian_breakout` | `donchian_agent` | `lookback=20` | `b6dbc653a576` |
| `ma_trend` | `ma_trend_agent` | `fast=5`, `slow=20` | `7456b6a781c0` |
| `mean_reversion` | `mean_reversion_agent` | `period=20`, `threshold_pct=1.5` | `a8f4ff87943f` |

Mean reversion's DEMO threshold is **1.5%**, not the module default of 1.0%.
The harness snapshot records both values so a later edit cannot silently change
the evaluated strategy.

---

## 3. Architecture

Stage 3AH is an orchestration layer, not a second backtesting engine. Every
fill, fee, stop, target, risk check and equity mark still happens in
`backend/app/services/backtest/engine.py`.

```
PostgreSQL candles (pinned source)
        │
        ▼
data_quality.validate_candles          ← fatal checks + gap/outlier report
        │
        ▼
evaluation.period_window               ← period candles + exactly 20 warm-up bars
        │
        ▼
evaluation.run_production_strategy     ← loader → strategy adapter → engine
        │
        ▼
engine.BacktestEngine                  ← next-open fills, costs, stops, targets
        │
        ├── summarize_run               ← metrics, streaks, cost decomposition, bootstrap
        ├── run_buy_and_hold            ← same engine, same costs
        ├── cash_summary                ← 0% baseline
        ├── rolling_windows             ← seven half-year walk-forward windows
        └── regime_attribution          ← trend / volatility buckets
        │
        ▼
run_stage3ah_evaluation.py             ← JSON artifacts + SVG chart
```

Key files:

| File | Role |
| --- | --- |
| `backend/app/services/backtest/evaluation.py` | Frozen assumptions, periods, cost scenarios, production runner, summary metrics, regimes, walk-forward |
| `backend/app/services/backtest/data_quality.py` | Candle validation and gap reporting |
| `backend/app/services/backtest/engine.py` | Authoritative execution and accounting engine |
| `backend/app/services/backtest/costs.py` | Fee / spread / slippage model |
| `backend/app/services/backtest/risk.py` | Risk limits and per-trade sizing |
| `backend/app/services/backtest/metrics.py` | CAGR, volatility, Sharpe, Sortino, drawdown, Calmar, profit factor |
| `backend/app/services/backtest/baselines.py` | Buy-and-hold strategy |
| `backend/app/services/backtest/runner.py` | Candle loading, dataset fingerprints, git commit |
| `backend/scripts/run_stage3ah_evaluation.py` | End-to-end evaluation entry point |
| `backend/tests/test_stage3ah_evaluation.py` | Deterministic harness tests |

### Files changed in Stage 3AH

| File | Status | Change |
| --- | --- | --- |
| `backend/app/services/backtest/data_quality.py` | added + hardened | Fatal duplicate/order/timestamp/OHLC/volume checks; gap and suspect-bar reporting |
| `backend/app/services/backtest/evaluation.py` | added + hardened | Frozen assumptions, periods, cost scenarios, production runner, summary, regimes, walk-forward; period slicing for benchmarks and end-of-data accounting |
| `backend/scripts/run_stage3ah_evaluation.py` | added + hardened | End-to-end runner, JSON/SVG output, harness hashes, demo-consistency check |
| `backend/tests/test_stage3ah_evaluation.py` | added | 19 deterministic tests for configuration, data quality, warm-up isolation, fills and liquidation |
| `docs/STAGE3AH_HISTORICAL_VALIDATION.md` | added | This report |
| `docs/research/stage3ah/stage3ah_summary.json` | added | Compact structured results |
| `docs/research/stage3ah/stage3ah_results.json` | added | Full structured results with daily series |
| `docs/research/stage3ah/stage3ah_equity_drawdown.svg` | added | Equity and drawdown chart |

No other production file was modified. The engine, cost model, risk engine,
metrics and strategy implementations are unchanged from the DEMO runtime.

### Look-ahead and execution guarantees

The engine already enforced these before Stage 3AH; the harness verifies them
again on the production-strategy path:

1. **History truncation.** The strategy sees `candles[: index + 1]` — never a
   future bar.
2. **Signal-bar latency.** A decision made on bar `t` cannot fill before bar
   `t + latency_bars`; `latency_bars=1` here.
3. **Next-open fills.** Entry and strategy-exit orders fill at the next bar's
   open, not the signal bar's close.
4. **Adverse price concession.** Spread and slippage are applied against the
   trade on both sides.
5. **Conservative intrabar tie-break.** If one candle touches both stop and
   target, the stop is assumed to have hit first (a loss).
6. **End-of-data liquidation.** A position still open on the last bar is
   liquidated at that bar's close and recorded as `end_of_data`; it is not
   silently dropped.
7. **Warm-up isolation.** The 20 pre-period bars inform indicators but cannot
   produce a trade before the period start; the harness asserts this for every
   strategy and for the benchmark.

---

## 4. Dataset and data integrity

### Provenance

| Field | Value |
| --- | --- |
| Source row | `40170187-3205-4609-819e-4b02ad467a7c` |
| Source name | `dataset_file:BTCUSDT-1h-20210101-20260901.json` |
| Dataset file SHA-256 | `52e9ce9b8924bbcb9ed9c69a25017ec5547f7dce6dc79fd70657d9cc7ea8fe69` |
| Importer version | `3v.1` |
| Market-data only | `true` |
| Symbol / timeframe | BTCUSDT / 1h |
| Requested interval | 2021-01-01T00:00:00Z → 2024-07-01T00:00:00Z |
| Loaded candles | 30,634 |
| First open | 2021-01-01T00:00:00Z |
| Last open | 2024-06-30T23:00:00Z |
| Dataset fingerprint | `7642d3cfb5c602f2` |
| Selection fingerprint | recorded in the result JSON |

The dataset file is market-data-only; its manifest does not encode a provider.
Prior Stage 3M/3Z audits recorded the historical source as Binance rather than
Nobitex, so these results describe a Binance-style BTCUSDT series, not the
Nobitex BTC/IRT order book.

### Integrity report

| Check | Result | Fatal? |
| --- | ---: | :---: |
| Rows loaded | 30,634 | — |
| Expected hourly bars | 30,648 | — |
| Missing bars | 14 (0.046%) in 7 gaps | No (warning) |
| Duplicate rows / timestamps | 0 / 0 | Yes if non-zero |
| Out-of-order rows | 0 | Yes if non-zero |
| Invalid OHLC relationships | 0 | Yes if non-zero |
| Invalid volume | 0 | Yes if non-zero |
| Non-positive prices | 0 | Yes if non-zero |
| Naive timestamps | 0 | Yes if non-zero |
| Incomplete (not closed) bars | 0 | Yes if non-zero |
| Misaligned declared duration | 4 bars | No |
| Zero-volume bars | 2 | No |
| Fatal issues | none | — |

The 14 missing bars are gaps in the historical record, not rows dropped by the
harness. They are left as gaps; the engine does not interpolate prices.

| Gap after | Gap before | Missing bars |
| --- | --- | ---: |
| 2021-02-11 03:00 | 2021-02-11 05:00 | 1 |
| 2021-03-06 01:00 | 2021-03-06 03:00 | 1 |
| 2021-04-20 01:00 | 2021-04-20 04:00 | 2 |
| 2021-04-25 04:00 | 2021-04-25 08:00 | 3 |
| 2021-08-13 01:00 | 2021-08-13 06:00 | 4 |
| 2021-09-29 06:00 | 2021-09-29 09:00 | 2 |
| 2023-03-24 12:00 | 2023-03-24 14:00 | 1 |

The four misaligned bars have a declared `close_time` that is not exactly one
interval after `open_time` (for example an exchange maintenance bar). They are
kept and flagged rather than repaired. The two zero-volume bars are also kept
and flagged. Neither condition changes the accounting path.

Data policy `3u.1` was enforced before loading: the development interval
`[2021-01-01, 2024-07-01)` is authorized, and everything from 2024-07-01 to
2026-09-01 is reserved. No reserved candle was read.

---

## 5. Periods and execution assumptions

### Evaluation periods

| Period | Start | End | Actual bars | Purpose |
| --- | --- | --- | ---: | --- |
| Development | 2021-01-01 | 2023-01-01 | 17,507 | In-sample reference: 2021 bull run then 2022 bear |
| Validation | 2023-01-01 | 2024-01-01 | 8,759 | Out-of-sample #1: 2023 recovery |
| Test | 2024-01-01 | 2024-07-01 | 4,368 | Untouched final test: 2024 H1 |
| Full | 2021-01-01 | 2024-07-01 | 30,634 | Authorized development interval, context only |

"Actual bars" excludes the 20 pre-period warm-up bars supplied to validation and
test. The splits are chronological; no period shares a candle with another.
No parameter was selected on any split, so "development" is an in-sample
reference rather than a fitted training set.

### Capital, sizing and risk

| Assumption | Value |
| --- | --- |
| Initial capital | 1,000 USDT |
| Risk per trade (configured) | 1% of current equity |
| Risk per trade (effective) | ≈0.5% of current equity — the 50% exposure budget halves the 1% request (see Stage 3AI) |
| Stop loss | 2% from entry |
| Take profit | 4% from entry |
| Position sizing model | Risk-based, with a 50% sizing budget |
| Effective notional at start | ≈250 USDT (25% of starting equity) per trade |
| Simultaneous positions | 1 |
| Direction | Long only |
| Max holding period | Not capped by time; the engine's stale-data time exit is disabled |
| Portfolio kill switches | Daily loss, weekly loss, drawdown, emergency stop all disabled |

The 25% notional is the DEMO 250 USDT cap at the 1,000 USDT starting balance.
The engine caps a fraction of current equity, so after gains it can deploy
slightly more than an absolute 250 USDT; the direction of that difference is
recorded in §9. Because the 50% budget is applied before the 1% request, the
realised risk is ≈0.5% of equity, not the configured 1%; the Stage 3AI audit
verifies this from the trade ledger. The correction is a label only — no P&L,
cost or result changes.

Portfolio kill switches are disabled deliberately. They truncate activity but do
not create a strategy edge; including them would make it harder to attribute
performance to the signal. The DEMO competition does apply them, which is a
backtest-vs-DEMO gap.

### Cost model

| Component | Baseline | Applied to |
| --- | ---: | --- |
| Taker fee | 0.25% per side | Entry and exit notional |
| Spread | 1 bp per side | Adverse price concession |
| Slippage | 5 bp per side | Adverse price concession |
| Total price concession | 6 bp per side | Entry and exit |
| Round-trip cost rate | 0.62% | Fee + spread + slippage on both sides |

The 1 bp spread is the half-spread of the DEMO simulator's configured 2 bp
spread; historical candles carry no bid/ask, so the whole concession is modelled
as spread + slippage exactly as the DEMO book-less path does. The 0.25% taker
fee matches the DEMO `taker_fee_rate`. Maker fees are not assumed, so every
fill is charged the taker rate.

### Cost-sensitivity scenarios (full interval only)

| Scenario | Fee / side | Spread / side | Slippage / side |
| --- | ---: | ---: | ---: |
| Frictionless | 0.00% | 0 bp | 0 bp |
| Low | 0.10% | 0.5 bp | 2 bp |
| Baseline | 0.25% | 1 bp | 5 bp |
| High | 0.40% | 2 bp | 15 bp |

---

## 6. Methodology

### 6.1 Splits and warm-up

Each period is evaluated on its own candles plus exactly 20 preceding bars. The
warm-up bars are before the period start; the harness asserts that no trade
opens inside them. For development there are no preceding bars (the dataset
begins on 2021-01-01), so the indicator warm-up happens inside the period and
the first possible signal is later; this is disclosed rather than hidden.

### 6.2 Benchmarks

- **Buy-and-hold:** enters at the first period bar's open with 100% of capital,
  exits at the last period bar's close, and pays the same entry/exit costs.
- **Cash:** 0% return, no orders, no costs.

Both benchmarks use exactly the same data and cost model as the strategies.

### 6.3 Metric definitions

- **Net return:** `final_equity / initial_capital − 1`, after all costs.
- **Gross return:** `(initial_capital + Σ gross_pnl) / initial_capital − 1`.
  This adds realized costs back to the *same* trade path. It is not a separate
  no-cost simulation, because removing costs would change the equity path and
  therefore later position sizes.
- **CAGR:** annualised compound return; for the six-month test split the
  annualisation makes a +46.87% half-year look like +116.28% (the JSON records
  the span, and short-sample annualisation is explicitly flagged).
- **Sharpe / Sortino:** per-bar equity returns, risk-free rate 0, annualised by
  `sqrt(8760)` for 1h bars when the sample spans at least 30 days.
- **Max drawdown:** worst running-peak decline at a 1h bar close.
- **Profit factor:** gross wins / gross losses; `null` when there are no losses.
- **Expectancy per trade:** mean net PnL per round trip, in USDT.
- **Mean net R:** mean of `net_pnl / risk_amount` per trade. The 95% interval is
  a percentile bootstrap with 2,000 resamples and seed `20240101`.
- **Win-rate interval:** Wilson 95% interval.
- **Exposure:** share of 1h bars whose close was marked with an open position.

### 6.4 Reproduction

```bash
# from the repository root, with the pinned PostgreSQL source reachable
DATABASE_URL=postgresql+asyncpg://btcbot:btcbot@localhost:15432/btcbot \
  .venv/bin/python backend/scripts/run_stage3ah_evaluation.py \
  --out docs/research/stage3ah \
  --commit-json docs/research/stage3ah/stage3ah_summary.json \
  --svg docs/research/stage3ah/stage3ah_equity_drawdown.svg
```

The script is single-process and deterministic except for the seeded bootstrap.
It loads 30,634 candles into memory in one worker; no parallel simulations were
run. The published run was produced after the harness commit `3e097f1`, so the
`git_commit` field in the artifacts points at the code that produced them.

---

## 7. Results

### 7.1 Returns and risk by period

| Period | Strategy | Net | Gross | CAGR | Ann. vol | Sharpe | Sortino | Calmar | Max DD |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Development | Donchian | −41.52% | +0.43% | −23.54% | 8.73% | −3.03 | −1.74 | −0.55 | −42.70% |
| Development | MA trend | −82.78% | −7.54% | −58.53% | 12.30% | −7.10 | −5.07 | −0.70 | −83.40% |
| Development | Mean reversion | −70.85% | −2.66% | −46.03% | 13.34% | −4.56 | −2.86 | −0.64 | −71.43% |
| Validation | Donchian | −12.40% | +7.76% | −12.38% | 7.07% | −1.83 | −1.24 | −0.73 | −17.06% |
| Validation | MA trend | −35.49% | +13.19% | −35.45% | 8.17% | −5.31 | −4.04 | −0.97 | −36.49% |
| Validation | Mean reversion | +0.93% | +14.84% | +0.93% | 6.10% | +0.18 | +0.12 | +0.14 | −6.65% |
| Test | Donchian | −13.35% | −1.60% | −24.89% | 8.09% | −3.50 | −2.25 | −1.69 | −14.72% |
| Test | MA trend | −23.60% | +2.00% | −41.59% | 9.47% | −5.63 | −4.08 | −1.68 | −24.81% |
| Test | Mean reversion | −12.76% | +1.32% | −23.87% | 9.42% | −2.85 | −1.79 | −1.57 | −15.16% |
| Full | Donchian | −55.55% | +4.13% | −20.70% | 8.21% | −2.78 | −1.71 | −0.37 | −56.64% |
| Full | MA trend | −91.51% | −5.05% | −50.62% | 10.88% | −6.43 | −4.66 | −0.55 | −91.85% |
| Full | Mean reversion | −73.94% | +2.55% | −31.93% | 11.19% | −3.38 | −2.14 | −0.43 | −74.84% |

### 7.2 Trade statistics by period

`Mean net R` is shown with its 95% bootstrap interval. A negative interval that
does not cross zero is evidence that the per-trade expectancy is negative after
costs, not merely a noisy average.

| Period | Strategy | PF | Win rate | Avg win | Avg loss | Expectancy | Mean net R [95% CI] | Trades | Avg bars | Exposure | Longest loss streak |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Development | Donchian | 0.63 | 30.63% | 6.81 | −4.80 | −1.25 | −0.318 [−0.464, −0.176] | 333 | 16.5 | 31.30% | 12 |
| Development | MA trend | 0.51 | 25.10% | 3.45 | −2.27 | −0.83 | −0.350 [−0.414, −0.288] | 996 | 8.2 | 46.78% | 17 |
| Development | Mean reversion | 0.62 | 34.56% | 4.34 | −3.71 | −0.93 | −0.319 [−0.411, −0.227] | 761 | 9.8 | 42.49% | 15 |
| Validation | Donchian | 0.71 | 29.63% | 7.63 | −4.52 | −0.92 | −0.192 [−0.391, +0.017] | 135 | 29.1 | 44.71% | 28 |
| Validation | MA trend | 0.51 | 23.30% | 4.19 | −2.48 | −0.93 | −0.228 [−0.313, −0.142] | 382 | 11.6 | 50.68% | 19 |
| Validation | Mean reversion | 1.03 | 51.69% | 6.22 | −6.44 | +0.10 | +0.025 [−0.241, +0.280] | 89 | 44.8 | 45.39% | 5 |
| Test | Donchian | 0.55 | 32.10% | 6.20 | −5.36 | −1.65 | −0.350 [−0.613, −0.067] | 81 | 23.3 | 43.09% | 8 |
| Test | MA trend | 0.47 | 24.60% | 4.57 | −3.16 | −1.26 | −0.286 [−0.407, −0.144] | 187 | 12.4 | 52.69% | 12 |
| Test | Mean reversion | 0.65 | 37.50% | 6.55 | −6.05 | −1.33 | −0.280 [−0.543, −0.003] | 96 | 20.7 | 45.19% | 7 |
| Full | Donchian | 0.63 | 30.66% | 5.69 | −3.98 | −1.01 | −0.292 [−0.403, −0.181] | 548 | 20.6 | 36.93% | 28 |
| Full | MA trend | 0.51 | 24.60% | 2.47 | −1.58 | −0.58 | −0.313 [−0.361, −0.264] | 1,565 | 9.6 | 48.81% | 19 |
| Full | Mean reversion | 0.64 | 36.47% | 3.77 | −3.39 | −0.78 | −0.280 [−0.363, −0.197] | 946 | 14.4 | 44.45% | 15 |

The win rates are all below 37% except mean reversion in validation (51.69%).
The average win is larger than the average loss for every strategy, but not by
enough to overcome the low hit rate plus costs. Donchian's full-interval losing
streak of 28 trades is the longest of the three.

### 7.3 Benchmarks

| Benchmark | Period | Net | Gross | CAGR | Sharpe | Sortino | Max DD | Final equity | Trades |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Buy & hold | Development | −43.30% | −42.81% | −24.72% | +0.004 | +0.004 | −77.20% | 566.99 | 1 |
| Buy & hold | Validation | +154.22% | +155.32% | +154.39% | +2.41 | +2.44 | −21.74% | 2,542.24 | 1 |
| Buy & hold | Test | +46.87% | +47.64% | +116.28% | +1.74 | +1.71 | −22.69% | 1,468.72 | 1 |
| Buy & hold | Full | +115.15% | +116.13% | +24.50% | +0.66 | +0.66 | −77.20% | 2,151.53 | 1 |
| Cash | All | 0.00% | 0.00% | n/a | n/a | n/a | n/a | 1,000.00 | 0 |

The buy-and-hold full-period Sharpe is modest (0.66) and its drawdown is severe
(−77.20%), but it still dominates every strategy on net return and on return
per unit of drawdown (Calmar +0.32 vs −0.37 to −0.55).

### 7.4 Cost decomposition (full interval)

| Strategy | Fees | Spread | Slippage | Total costs | % of initial capital | Cost per round trip |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Donchian | 481.34 | 19.25 | 96.27 | 596.86 | 59.69% | 1.09 |
| MA trend | 697.32 | 27.89 | 139.46 | 864.68 | 86.47% | 0.55 |
| Mean reversion | 616.87 | 24.67 | 123.37 | 764.92 | 76.49% | 0.81 |
| Buy & hold | 7.89 | 0.32 | 1.58 | 9.78 | 0.98% | 9.78 |

Costs are cumulative over the run and can exceed the remaining equity because
the position size shrinks as the account loses money. The per-trade figure is
the average over a different number of trades, so MA trend's lower per-trade
cost reflects its much larger trade count, not a cheaper cost model.

Fees are the dominant component (80-81% of total costs for all three
strategies). The 0.25% taker fee is charged on both sides of every round trip;
for MA trend and mean reversion the fee bill alone (697 and 617 USDT) is larger
than the 1,000 USDT starting capital, despite the position size shrinking as
the account loses money.

### 7.5 Cost sensitivity (full interval, net return)

| Scenario | Donchian | MA trend | Mean reversion | Buy & hold |
| --- | ---: | ---: | ---: | ---: |
| Frictionless (0 / 0 / 0) | +0.59% | −0.53% | +13.13% | +116.49% |
| Low (0.10% / 0.5 bp / 2 bp) | −27.32% | −63.71% | −37.86% | +115.95% |
| Baseline (0.25% / 1 bp / 5 bp) | −55.55% | −91.51% | −73.94% | +115.15% |
| High (0.40% / 2 bp / 15 bp) | −76.64% | −98.95% | −93.93% | +114.04% |

Even at zero cost, Donchian and MA trend are approximately flat and mean
reversion's +13.13% over 3.5 years is far below buy-and-hold. At the low-cost
scenario, all three are still clearly negative. The strategies do not have a
cost-robust edge: their gross signal is near zero, and any realistic fee level
turns it negative.

### 7.6 Walk-forward windows

Seven rolling half-year windows. Each cell is net return for that window; the
last window ends on 2024-06-28 because the dataset ends on 2024-06-30.

| Window | Donchian | MA trend | Mean reversion | Buy & hold |
| --- | ---: | ---: | ---: | ---: |
| 2021-01-01 → 2021-07-02 | −12.54% | −47.00% | −43.14% | +14.84% |
| 2021-07-02 → 2021-12-31 | −8.11% | −28.55% | −13.61% | +38.65% |
| 2021-12-31 → 2022-07-01 | −16.81% | −35.09% | −32.09% | −57.90% |
| 2022-07-01 → 2022-12-30 | −12.53% | −29.76% | −13.11% | −18.55% |
| 2022-12-30 → 2023-06-30 | −2.67% | −17.43% | −0.86% | +81.96% |
| 2023-06-30 → 2023-12-29 | −9.05% | −21.11% | +2.22% | +38.96% |
| 2023-12-29 → 2024-06-28 | −13.93% | −24.78% | −12.76% | +44.61% |
| **Positive windows** | **0 / 7** | **0 / 7** | **1 / 7** | **4 / 7** |

The result is not a single bad regime: Donchian and MA trend lose in every
window, and mean reversion's one positive window (+2.22% in 2023 H2) is small
and not repeated in the untouched test window that follows it.

### 7.7 Regime attribution (full interval)

Trend buckets are assigned from the candle history available at the time; the
`insufficient_history` bucket contains early bars whose regime could not yet be
classified. PnL is in USDT.

| Strategy | Trend bucket | Gross PnL | Costs | Net PnL | Trades | Wins |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Donchian | Bull | +51.97 | 267.54 | −215.57 | 249 | 79 |
| Donchian | Bear | −42.63 | 153.64 | −196.27 | 141 | 40 |
| Donchian | Sideways | +33.10 | 136.97 | −103.87 | 133 | 41 |
| Donchian | Insufficient history | −1.09 | 38.71 | −39.80 | 25 | 8 |
| MA trend | Bull | +11.32 | 326.75 | −315.43 | 632 | 159 |
| MA trend | Bear | −92.97 | 251.67 | −344.64 | 494 | 101 |
| MA trend | Sideways | +38.20 | 156.00 | −117.81 | 351 | 95 |
| MA trend | Insufficient history | −7.01 | 130.25 | −137.26 | 88 | 30 |
| Mean reversion | Bull | +140.31 | 191.02 | −50.71 | 244 | 112 |
| Mean reversion | Bear | −7.13 | 356.21 | −363.34 | 482 | 168 |
| Mean reversion | Sideways | −66.21 | 90.49 | −156.70 | 129 | 38 |
| Mean reversion | Insufficient history | −41.48 | 127.21 | −168.69 | 91 | 27 |

| Strategy | High-vol gross / net | Normal-vol gross / net |
| --- | ---: | ---: |
| Donchian | +0.34 / −122.35 | +42.10 / −393.37 |
| MA trend | −39.66 / −318.66 | −3.79 / −459.23 |
| Mean reversion | +23.11 / −227.56 | +43.85 / −343.19 |

Every strategy has at least one regime where gross PnL is positive, but no
strategy has a regime where net PnL is positive. The cost bill is spread across
all buckets, so a regime-favourable gross signal is not enough to produce a
favourable net result.

---

## 8. Interpretation and robustness

1. **The strategies are cost-dominated, not signal-dominated.** Gross returns
   are within a few percent of zero over 3.5 years, while baseline costs are
   60-86% of initial capital. A strategy that trades hundreds or thousands of
   times per year at 0.62% round-trip cost needs a very large gross edge before
   it can compound.

2. **The negative result is consistent across splits and windows.** It is not
   produced by one bad half-year, one regime, or one split. Donchian and MA
   trend lose in every walk-forward window; mean reversion has one small
   positive window and then loses in the untouched test split.

3. **The uncertainty is not hiding a positive edge.** The full-period and
   test-period mean net R intervals are entirely below zero for all three
   strategies. The validation mean reversion interval crosses zero, and its
   +0.93% point estimate is small relative to its own drawdown and costs.

4. **Buy-and-hold is the relevant opportunity cost.** Every strategy lost to
   simply holding BTC over the full interval, despite BTC's −77% drawdown.
   This does not make buy-and-hold a recommendation; it makes the strategies'
   failure to beat a passive baseline a material finding.

5. **No parameter was tuned after seeing the test split.** The parameters were
   frozen from the DEMO bots before the run. Any later change to these
   strategies would need a new pre-registered evaluation on data that has not
   been used for selection.

6. **The 2024 H1 test is short.** Six months is enough to reject a large,
   persistent edge but not enough to estimate a small one precisely. The
   walk-forward windows and the full-interval bootstrap provide the broader
   evidence; the test split is the cleanest single out-of-sample check.

---

## 9. Backtest vs DEMO: known gaps

The harness mirrors the DEMO configuration where historical OHLC permits, but
it is not a tick-level replica of the DEMO simulator. These gaps bound how the
results should be read.

| Dimension | DEMO competition | Stage 3AH backtest | Likely direction |
| --- | --- | --- | --- |
| Venue / series | Nobitex BTCUSDT order book, live candles | Pinned Binance-style BTCUSDT 1h dataset | Different market microstructure; results do not transfer directly to BTC/IRT or Nobitex execution |
| Entry/exit order type | Market by default; limit orders with 1h TTL; partial fills enabled | Market-only, full fill at next bar open | Backtest is simpler; partial fills and limit misses are not modelled |
| Fee | Taker 0.25%, maker 0.15% | Taker 0.25% on both sides | Backtest is conservative for any fill that would have been maker |
| Spread / slippage | 2 bp spread + 5 bp slippage | 1 bp half-spread + 5 bp slippage | Same total 6 bp per side; no book depth or size impact |
| Latency | Seconds to minutes in the live runner | One full 1h bar | Backtest is much more conservative on timing |
| Position cap | Absolute 250 USDT `max_quote_per_trade` / `max_position_size` | 25% of current equity (≈250 USDT at start, grows with equity) | Backtest can deploy slightly more after gains |
| Portfolio kill switches | Daily loss 30, max drawdown 50, max consecutive losses 4, order-frequency and error limits | Disabled | Backtest may take trades the DEMO bot would have stopped out of; direction is strategy-dependent |
| Stale-data control | 180 seconds | Disabled (the engine's 5-bar time exit would otherwise cap every trade at 5h) | Backtest allows longer holds; DEMO may exit or refuse stale signals |
| Funding / borrow / leverage | None | None | Comparable |
| Accounting | DEMO simulator wallet | Engine ledger with fees, spread, slippage, realized/unrealized equity | Same economic quantities, different implementation |

The net direction of these gaps is ambiguous. The one-bar latency and
taker-only fees make the backtest conservative; full fills and disabled kill
switches make it permissive. The results are therefore a **research estimate**,
not a forecast of DEMO P&L.

---

## 10. Tests and verification

### New deterministic tests

`backend/tests/test_stage3ah_evaluation.py` adds 19 tests covering:

- the production strategies load from the trading registry;
- the frozen DEMO parameters and source hashes are what the bots carry, and
  mean reversion's 1.5% threshold is not collapsed to the 1.0% module default;
- clean series pass; missing candles are a warning; duplicate, out-of-order,
  naive, incomplete and invalid-OHLC candles are fatal; zero volume is a
  visible warning;
- the 20-bar warm-up is exactly the declared prefix, no trade opens inside it,
  and a warm-up window never reaches a later candle;
- a Stage 3AH entry fills at the **next open** with the adverse concession,
  not at the signal close; the exit is also a later reference;
- buy-and-hold liquidates and counts its final position; the cash baseline has
  no trades and no costs;
- every default period is inside the authorized development interval.

All 19 pass. The tests use synthetic candles and do not touch the database.

### Full suite

Under the environment override used for the pinned PostgreSQL container:

```text
1,121 passed
```

Two environment-specific items were excluded and are disclosed here rather
than hidden:

- `backend/tests/test_trading_api.py` (3 tests) starts DEMO bots and needs a
  running Redis and the live simulator; it mutates bot state and is not part of
  the historical harness. Skipping it also respects the "do not modify DEMO
  state" constraint.
- `test_postgres_compose_configuration_matches_runtime_settings` asserts the
  compose host port is `5432`. This machine runs the project PostgreSQL on host
  port `15432` because `5432` is occupied by another project, so the test's
  hard-coded literal cannot match the runtime override. The compose file itself
  is unchanged.

`ruff check` passes on every changed file. `mypy --strict` passes on
`data_quality.py`, `evaluation.py` and `run_stage3ah_evaluation.py`.

A second run after committing the harness produced identical headline numbers,
confirming determinism (the only seeded randomness is the bootstrap).

---

## 11. Artifacts

| Artifact | Path | Size |
| --- | --- | ---: |
| This report | `docs/STAGE3AH_HISTORICAL_VALIDATION.md` | — |
| Compact structured summary | `docs/research/stage3ah/stage3ah_summary.json` | 176 KB |
| Full result set (includes daily equity/drawdown series) | `docs/research/stage3ah/stage3ah_results.json` | 746 KB |
| Equity and drawdown chart | `docs/research/stage3ah/stage3ah_equity_drawdown.svg` | 158 KB |

The summary JSON records the frozen assumptions, the strategy snapshots and
source hashes, the data-quality report, all period results, the cost-sensitivity
scenarios, the walk-forward windows, the regime attribution, the bootstrap
settings and the DEMO-consistency check. The full result set adds the daily
equity and drawdown series used by the chart.

### Publication record

| Item | Value |
| --- | --- |
| Harness scaffolding commit | `3154a06` — `feat(backtest): add stage 3AH data-quality and evaluation harness` |
| Harness commit | `3e097f1` — `feat(backtest): harden stage 3AH historical evaluation harness` |
| `git_commit` recorded in artifacts | `3e097f11124f6ec916b57dce61f02df8aa3c1ab9` |
| Results and report commit | `9937b80` — `docs(research): publish stage 3AH historical validation results` |
| Branch | `main` |
| Push status | pushed to `origin/main` |

---

## 12. Limitations

- **Single asset, single series.** Only BTCUSDT 1h; no cross-asset or
  cross-venue validation.
- **Historical proxy, not the trading venue.** The dataset is Binance-style,
  not the Nobitex book the DEMO bots trade.
- **Frozen, uncalibrated costs.** The 0.25% taker fee and 6 bp per-side
  concession are the project's frozen assumptions, not an empirical estimate of
  this account's fills. The cost-sensitivity table shows how much the
  conclusion depends on them; the conclusion survives the low-cost scenario.
- **OHLC fills.** Intrabar path is unknown. The stop-wins tie-break is
  deliberately pessimistic; it can understate a strategy that would have hit
  the target first, but it cannot manufacture an edge.
- **No partial fills, queue position or market impact.** Position sizes are
  small (≈250 USDT at the start), so impact is likely minor, but it is not
  modelled.
- **No funding, borrow, taxes or exchange withdrawal costs.** Spot long-only,
  so funding is not applicable; taxes are jurisdiction-specific and excluded.
- **Short test split.** 2024 H1 is six months. Annualised figures for that
  split are labelled and can be large; use the raw six-month return for
  interpretation.
- **No multiple-testing correction.** Three strategies and several periods are
  reported. The consistency of the negative result across windows and the
  below-zero bootstrap intervals make a false positive unlikely, but the
  report does not claim a formal family-wise error rate.
- **Selection history.** The strategies were chosen for the DEMO competition
  before this evaluation; this is not a fresh universe-wide search. Even so,
  the DEMO selection itself is a form of prior selection that a single
  historical evaluation cannot undo.
- **Kill switches disabled.** The backtest does not reproduce the DEMO daily
  loss, drawdown and consecutive-loss stops. Those stops would truncate some
  losing sequences, so the backtest's path is not the DEMO path.
- **Missing bars.** Fourteen hourly bars are absent. The engine treats the
  series as contiguous in bar count and does not interpolate; a gap can change
  indicator timing and fill references around those hours.
- **Survivorship and data revision.** The dataset is pinned and hashed, so the
  run is reproducible, but it is still one historical snapshot of a market that
  can be revised by its source.

---

## 13. Recommendation

1. **Do not promote these three configurations to LIVE.** The historical
   evidence is negative after realistic costs on every split and in every
   walk-forward window for two of the three strategies.

2. **Keep them in DEMO.** The DEMO competition is the right place to observe
   execution behaviour, but the historical result should not be presented as a
   validated edge.

3. **Do not tune parameters on these results.** Searching for a lookback,
   threshold, stop or target that makes the 2021-2024 sample profitable would
   overfit the same data and invalidate the out-of-sample claim. Any new
   configuration needs a new pre-registration and a fresh, untouched test
   interval.

4. **If the research continues, start from cost and turnover.** The dominant
   term is the fee bill from hundreds or thousands of round trips. A useful
   next hypothesis is a materially lower-turnover design with a gross edge
   large enough to survive the high-cost scenario, evaluated with the same
   harness and a pre-registered success criterion (for example, a mean net R
   confidence interval entirely above zero on an untouched split).

5. **Close the DEMO-vs-backtest gaps before comparing live and historical
   P&L.** In particular: kill switches, absolute position caps, limit-order
   partial fills, stale-data handling and the venue's actual fee/spread regime.
   Without that, a DEMO result and a backtest result are not measuring the same
   thing.

---

## Appendix A — Data-quality gap log

| # | After | Before | Missing bars |
| ---: | --- | --- | ---: |
| 1 | 2021-02-11T03:00:00Z | 2021-02-11T05:00:00Z | 1 |
| 2 | 2021-03-06T01:00:00Z | 2021-03-06T03:00:00Z | 1 |
| 3 | 2021-04-20T01:00:00Z | 2021-04-20T04:00:00Z | 2 |
| 4 | 2021-04-25T04:00:00Z | 2021-04-25T08:00:00Z | 3 |
| 5 | 2021-08-13T01:00:00Z | 2021-08-13T06:00:00Z | 4 |
| 6 | 2021-09-29T06:00:00Z | 2021-09-29T09:00:00Z | 2 |
| 7 | 2023-03-24T12:00:00Z | 2023-03-24T14:00:00Z | 1 |

## Appendix B — Result-field guide

| Field | Meaning |
| --- | --- |
| `net_return` | Final equity / initial capital − 1, after costs |
| `gross_return` | Costs added back to the same net path (not a separate run) |
| `final_equity` | Ending wallet value in USDT |
| `cagr` | Annualised compound return; check `insufficient_sample_for_annualisation` |
| `annualized_volatility` | Annualised standard deviation of per-bar equity returns |
| `sharpe`, `sortino`, `calmar` | Risk-adjusted return statistics |
| `max_drawdown` | Worst running-peak decline at a bar close |
| `profit_factor` | Gross wins / gross losses; `null` if there are no losses |
| `win_rate`, `win_rate_wilson_95` | Hit rate and its Wilson 95% interval |
| `average_win`, `average_loss` | Mean net PnL of winning / losing round trips |
| `expectancy_per_trade` | Mean net PnL per round trip |
| `mean_net_r`, `mean_net_r_95_ci` | Mean net R and seeded percentile bootstrap interval |
| `trade_count`, `round_trip_trades` | One entry and one exit per trade |
| `filled_orders` | Entry and exit fills (2 × round trips) |
| `valid_signals` | Actionable signals produced by the strategy |
| `rejected_signals` | Signals refused by the engine (with examples) |
| `positions_liquidated_at_end` | Positions force-closed at the final bar |
| `open_positions_at_end` | Always 0 after the engine's end-of-data liquidation |
| `exposure` | Share of bars marked with an open position |
| `costs` | Fees, spread, slippage and total cost decomposition |
| `exit_reasons` | Counts by stop, target, strategy exit and end-of-data |
| `regimes` | Gross/net PnL, costs, trades and wins by trend/volatility bucket |
| `monthly_returns`, `yearly_returns` | Per-bucket returns (the first bucket is absent by construction because it has no prior close) |
