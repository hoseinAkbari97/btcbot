# Stage 3AQ — Isolated Implementation Report

**Status:** IMPLEMENTATION COMPLETE — READY FOR INDEPENDENT AUDIT  
**Date:** 2026-12-16  
**Stage:** 3AQ (isolated implementation and deterministic synthetic testing only)  
**Candidate:** `btcusdt_4h_trend_pullback_continuation_v1` v1.0.0  
**Implementation commit:** `f99bff43bee7906aaae047034a1a2745553fd0a6`  
**Implementation decision:** No historical evaluation, optimization, DEMO registration, or LIVE trading was performed.

## 1. Scope

Stage 3AQ implements the frozen Stage 3AP candidate in an isolated research-only module and proves the implementation with deterministic synthetic tests. It does not:

- load, inspect, evaluate, or report performance on the real historical dataset;
- access the quarantined or untouched test periods;
- optimize, tune, rescue, or reinterpret the permanently rejected Stage 3AN/3AO Donchian candidate;
- register the strategy in any production, DEMO, or LIVE path;
- modify Stage 3AL/3AM frozen implementation or harness code;
- report any historical return, win rate, profitability, or edge claim.

The implementation is a specification executable, not evidence of profitability.

## 2. Preconditions verified before implementation

| Check | Result |
|---|---|
| Branch | `main` |
| HEAD at start | `c416811f3df92885bb4b979304edffcfa9aeeea2` |
| Working tree before Stage 3AQ | clean |
| `origin/main` sync | `0 0` |
| Stage 3AP research commit | `5ec75d736629e9735e37634933dfc48fad10ea97` |
| Stage 3AP preregistration commit | `22f8cb38d75b0b685c37182e51bf29150eacdff5` |
| Stage 3AP decision commit | `c416811f3df92885bb4b979304edffcfa9aeeea2` |
| Stage 3AO closure commit | `11338417adca3949a4175d945121d51bd39e0caf` |
| Frozen preregistration SHA-256 | `a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484` |

The frozen Stage 3AP preregistration, selected-strategy specification, SHA256SUMS, and decision artifacts are unchanged by this stage. A diff against `c416811` for the frozen Stage 3AP files, Stage 3AL/3AM code, cost primitives, and market-data schemas is empty.

## 3. Implementation architecture

New isolated module:

- `backend/app/services/backtest/stage3aq/__init__.py`
- `backend/app/services/backtest/stage3aq/btcusdt_4h_trend_pullback_continuation.py`

New deterministic test module:

- `backend/tests/test_stage3aq_trend_pullback_continuation.py`

The module is standalone and research-only. It does not import or register with `default_registry`, production strategies, DEMO configuration, or LIVE execution. It reuses only the public `CandleData`/`Timeframe` schema contract.

The runner is a pure function over an ordered sequence of completed candles. It has no data loader, no network access, no filesystem access, no randomness, no wall-clock dependency, and no global mutable state. This deliberately prevents Stage 3AQ from touching unauthorized historical periods.

## 4. Frozen rules implemented

### 4.1 Indicators

- SMA200 is the simple mean of the current and 199 prior closes.
- SMA200 slope is `SMA200[t] - SMA200[t-30]`; the uptrend condition is strictly positive.
- ATR20 is the simple mean of 20 true ranges, not Wilder-smoothed.
- `prior_high_30[t]` is the maximum high over `[t-30, t-1]`; the current bar is excluded.
- The first eligible signal index is `t = 229`.
- All signals use completed bars only.

### 4.2 Entry

At completed bar `t` with no open position, all conditions must hold:

1. `t >= 229`;
2. `close[t] > SMA200[t]`;
3. `SMA200[t] > SMA200[t-30]`;
4. `close[t] <= 0.96 * prior_high_30[t]`;
5. `close[t] > close[t-1]`.

The signal is valid for exactly the next bar. At the next bar open:

```
E = quantize(open[t+1] * (1 + adverse_buy_rate), 0.000001, ROUND_HALF_UP)
target_price = prior_high_30[t]
```

Execution checks are applied in order:

1. `target_price >= E * 1.02`, otherwise the signal expires;
2. `S_trigger = E - 2.0 * ATR20[t] > 0`, otherwise no trade;
3. final size must satisfy `size * E >= 10.0 USDT`, otherwise no trade.

There is no standing order, no partial fill, no same-bar re-entry, and no pyramiding.

### 4.3 Sizing

```
equity = account equity at signal-bar close
planned_risk = equity * 0.01
S_fill = quantize(S_trigger * (1 - adverse_sell_rate), 0.000001, ROUND_HALF_UP)
risk_per_unit = E - S_fill
raw_size = planned_risk / risk_per_unit
exposure_cap = (0.50 * equity) / E
cash_cap = cash / (E * (1 + 0.0013))
size = floor_to_step(min(raw_size, exposure_cap, cash_cap), 0.000001)
```

The implementation records which cap binds, planned risk, initial risk, and effective risk at entry. It never reports 1% risk when a cap binds. Gap-through-stop losses are preserved in realized results rather than assumed away.

### 4.4 Exits

- Initial stop: `S_trigger = E - 2.0 * ATR20[t]`, fixed at entry.
- Stop fill: `S_fill = quantize(S_trigger * (1 - adverse_sell_rate), 0.000001, ROUND_HALF_UP)`.
- Stop is active from the entry bar onward.
- A bar opening at or below `S_trigger` fills at that open; otherwise a low at or below `S_trigger` fills at `S_trigger`.
- Target exit: a completed close at or above the fixed target schedules exit at the next open.
- Trend-break exit: a completed close below the current SMA200 schedules exit at the next open.
- Time exit: `bars_held = current_bar_index - entry_bar_index >= 60` at a completed close schedules exit at the next open.
- Priority: stop > target > trend break > time exit.
- A gap stop wins over a scheduled close-based exit.
- End of data: any open position is liquidated at the final bar close with adverse sell cost and sell fee.

## 5. Cost model

The module has its own `CostScenario` representation so the frozen components remain separately auditable. Each scenario stores fee, half-spread, slippage, and impact in basis points per side.

| Scenario | Fee/side | Half-spread | Slippage | Impact | Adverse/side | Round trip |
|---|---:|---:|---:|---:|---:|---:|
| Optimistic | 13 bp | 2 bp | 2 bp | 0 bp | 4 bp | 34 bp |
| Base | 13 bp | 5 bp | 5 bp | 2 bp | 12 bp | 50 bp |
| Conservative | 13 bp | 15 bp | 15 bp | 5 bp | 35 bp | 96 bp |

- Buy fill applies the adverse concession once.
- Sell fill applies the adverse concession once.
- Fee is `notional * 0.0013` per leg.
- The ledger reports fees, spread, slippage, impact, total cost, gross PnL, and net PnL separately.
- Costs are neither lowered, netted across legs, nor applied twice.
- Round-trip totals are asserted at import time to be exactly 34, 50, and 96 bp.

## 6. Trade ledger and accounting

Every trade records, at minimum:

- signal, entry, exit-signal, and exit-execution timestamps;
- signal bar, entry bar, and exit bar indices;
- entry and exit reference prices, distinct from execution prices;
- quantity, entry notional, initial stop trigger, initial stop fill, and target;
- planned risk, initial risk, effective risk at entry, and cap binding;
- gross PnL, entry fee, exit fee, total fees, spread, slippage, impact, total cost, and net PnL;
- realized R-multiple, holding bars, and exit reason.

The runner reconciles:

```
final_equity = initial_equity + sum(net_trade_pnl)
```

and publishes `reconciliation_ok` plus the six-decimal residual. A residual of zero is required by the tests.

## 7. Data validation

The runner validates all input before processing:

- BTCUSDT only;
- 4h timeframe only;
- closed candles only;
- UTC-aware open and close timestamps;
- positive and finite OHLC prices;
- finite, non-negative volume;
- `low <= min(open, close)`;
- `high >= max(open, close)`;
- `high >= low`;
- at least `230 + 1` bars;
- no duplicate timestamps;
- strictly increasing timestamps;
- exact 4h spacing, so missing bars are rejected.

No historical dataset is read by this module. The tests use synthetic fixtures only.

## 8. Verification results

Commands and results on Python 3.13.14, pytest 8.3.4, Ruff 0.9.6, mypy 1.15.0:

```
pytest backend/tests/test_stage3aq_trend_pullback_continuation.py \
       backend/tests/test_stage3aj_preregistration.py \
       backend/tests/test_stage3aj_v101_amendment.py \
       backend/tests/test_stage3al_btcusdt_4h_donchian_55_20.py \
       backend/tests/test_stage3am_harness_audit.py -o addopts='' -q
# 112 passed

ruff check backend/app/services/backtest/stage3aq \
           backend/tests/test_stage3aq_trend_pullback_continuation.py
# All checks passed

ruff format --check backend/app/services/backtest/stage3aq \
                  backend/tests/test_stage3aq_trend_pullback_continuation.py
# 3 files already formatted

mypy backend/app/services/backtest/stage3aq
# Success: no issues found in 2 source files
```

The Stage 3AQ test module contains 41 deterministic tests. They cover the requested 25 areas, plus explicit lookahead mutation and threshold-boundary tests. Details are in `docs/STAGE3AQ_TRACEABILITY.md`.

## 9. Known limitations and audit notes

- This is a research runner, not the production engine. It intentionally does not reuse engine internals whose behavior is outside the frozen Stage 3AP specification.
- The module has no historical-data loader and no period guard because it performs no data access at all. A future evaluation harness must independently enforce the authorized development and validation windows and must not touch quarantine or test periods.
- Cost components are additive concessions as frozen. Realized overlap between spread, slippage, and impact is unknown.
- The minimum notional and quantity step follow the frozen specification but are not venue-validated in this stage.
- Gross PnL is measured between reference prices. Fees and spread/slippage/impact are reported separately, with impact absorbing any six-decimal residual so that net cash movement and the ledger identity remain exact.
- No historical performance, profitability, or edge claim is made.

## 10. Isolation and non-changes

- No production strategy registry entry was added.
- No DEMO or LIVE configuration or state was changed.
- No Stage 3AL/3AM frozen code was changed.
- No dataset, database, or volume was modified or deleted.
- No Docker build or destructive Docker command was run.
- Every test uses synthetic candles.

## 11. Final decision

**IMPLEMENTATION COMPLETE — READY FOR INDEPENDENT AUDIT.**

Independent audit is the next gate. Historical evaluation remains unauthorized until that audit passes and a separate evaluation authorization is recorded.
