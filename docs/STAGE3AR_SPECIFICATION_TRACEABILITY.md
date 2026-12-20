# Stage 3AR — Specification Traceability Audit

**Candidate:** `btcusdt_4h_trend_pullback_continuation_v1` v1.0.0  
**Frozen authority:** `docs/research/stage3ap/preregistration.json`  
**Frozen preregistration SHA-256:** `a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484`  
**Implementation:** `backend/app/services/backtest/stage3aq/btcusdt_4h_trend_pullback_continuation.py`  
**Stage 3AQ tests:** `backend/tests/test_stage3aq_trend_pullback_continuation.py`  
**Stage 3AR independent tests:** `backend/tests/test_stage3ar_independent_audit.py`

All decisions below are PASS after direct code inspection and independent synthetic
verification. Implementation references are to the corrected source at hash
`6f3635715b4f65362b3019dcd0d22b3d237c121fb8777825eac714b08b40c8a6`.

## 1. Requirement-by-requirement decisions

| # | Frozen requirement | Implementation evidence | Independent verification | Decision |
|---:|---|---|---|---|
| 1 | Identity/version frozen | `STRATEGY_ID`, `STRATEGY_VERSION`, `PREREGISTRATION_SHA256`; exact frozen strings | `test_independent_isolation_and_source_dependencies` | PASS |
| 2 | SMA200 over close[t-199..t], requires t>=199 | `sma()` slices `index-period+1:index+1`, returns `None` otherwise | Independent loop `_sma`; exact values at 199/229; `test_independent_indicator_values_and_signal_time` | PASS |
| 3 | SMA200 slope = SMA[t] - SMA[t-30], strict `>` and t>=229 | `entry_signal()`, `is_uptrend()`, `SMA_SLOPE_LAG = 30` | `test_independent_prior_high_exact_window_and_uptrend_strictness` (slope equality fails with close>SMA) | PASS |
| 4 | ATR20 simple mean of 20 TR including previous close; requires t>=20 | `atr()` loops `t-19..t`, uses `candles[cursor-1].close`, no Wilder smoothing | Independent `_atr`; exact `0.636` fixture value and `None` at t=19 | PASS |
| 5 | Prior 30-bar high excludes current bar, window t-30..t-1 | `prior_high()` uses `candles[index-lookback:index]`, requires index>=30 | Independent `_prior_high`; t-31 excluded, t-30 included, t excluded | PASS |
| 6 | Warm-up t>=229; first eligible signal index 229 | `entry_signal()` rejects `index < WARMUP_BARS - 1`; `validate_candles()` requires `>= 231` bars for fill | `entry_signal(228) is None`, signal at 229; insufficient `<231` rejected | PASS |
| 7 | Entry condition `close[t] > SMA200[t]` | `entry_signal()` strict `>` | Exact equality fails in `test_independent_prior_high_exact_window_and_uptrend_strictness` | PASS |
| 8 | Entry condition `close[t] <= 0.96 * prior_high_30[t]` | `is_pullback()` uses exact Decimal `(1 - 0.04) * prior_high` | Exact 0.96 passes, +0.000001 fails in full-series test | PASS |
| 9 | Entry condition `close[t] > close[t-1]` | `is_stabilization()` strict `>` | Equal fails, +0.000001 passes in full-series test | PASS |
| 10 | Signal valid exactly one bar; no standing order | `_PendingEntry` cleared each bar; `pending_entry = None` after processing | Entry timing/target expiry tests; no skipped-signal late fill | PASS |
| 11 | Entry fill at open[t+1], adverse buy, quantize 0.000001 ROUND_HALF_UP | `entry_price = _q(raw_entry * (1 + costs.adverse_rate))` | Independent expected entry price and timestamp in `test_independent_sizing_stop_and_entry_execution` | PASS |
| 12 | Target fixed at signal-time prior high | `EntrySignal.target_price = high_30`; stored on trade; not recalculated | Current-bar high mutation cannot change target; target exit test | PASS |
| 13 | Target feasibility `target >= E * 1.02` inclusive | `passes_minimum_target()` exact Decimal `>=`; checked before sizing | Exact equality passes and `-0.000001` expires in `test_independent_target_feasibility_boundary_and_nonpositive_stop` | PASS |
| 14 | Stop trigger `S_trigger = E - 2.0 * ATR20[t] > 0` | Entry block requires positive stop trigger; `STOP_ATR_MULTIPLE = 2.0` | Non-positive stop expires signal; positive stop value verified independently | PASS |
| 15 | S_fill = quantize(S_trigger*(1-adverse_sell), 1e-6, ROUND_HALF_UP) | `stop_fill = _q(stop_trigger * (1 - adverse_rate))` | Independent expected stop fill in sizing/stop test | PASS |
| 16 | Stop active from entry bar onward | Intrabar stop block runs after entry fill on same bar and every later bar | Entry-bar stop test exits at stop on entry bar | PASS |
| 17 | Gap open <= S_trigger fills at open; else low<=S_trigger fills at S_trigger | `raw_exit = bar.open if bar.open <= stop_trigger else stop_trigger` | Independent entry-bar stop, gap open at 231 fills at gap open with adverse sell | PASS |
| 18 | Stop equality triggers | Uses `low <= stop_trigger` and `bar.open <= stop_trigger` | Stop equality test exits at exact trigger | PASS |
| 19 | Target exit on completed close >= target, next open, adverse sell + fee | Close-based schedule branch sets pending target; next bar open fills | Exact close target triggers exit at next open; intrabar high alone does not | PASS |
| 20 | Trend-break exit on completed close < SMA200, next open | Close branch uses strict `bar.close < current_sma` | Independent trend-break test confirms reason, signal timestamp, next-open price | PASS |
| 21 | Time exit `bars_held >= 60` at completed close, next open | `i - position.entry_bar_index >= MAX_HOLDING_BARS` | No schedule at 59; schedule at 60; fill at 61 bars held | PASS |
| 22 | Exit priority stop > target > trend > time | Intrabar stop evaluated before close scheduling; target `if/elif` trend then time; gap stop before pending exit | Same-bar stop beats target; gap stop beats pending target; intrabar high no target fill | PASS |
| 23 | Stop vs pending close-based exit gapped at next open | Pending exit block first checks `bar.open <= stop_trigger` and fills stop at open | Independent gap-stop-over-pending-target test | PASS |
| 24 | End-of-data liquidation at final bar close with adverse sell + fee | Final bar block closes any open position at `bar.close`; stop checked first | Independent end-of-data test; exit timestamp equals final close_time | PASS |
| 25 | Planned risk 1% of signal-close equity | `planned_risk = equity_at_signal * PLANNED_RISK_FRACTION` | Non-round equity `1000.000001` yields exact `10.00000001` planned risk | PASS |
| 26 | Exposure cap 50% of signal-close equity | `exposure_size = equity * 0.50 / E` | Independent exact exposure-bound quantity and notional <=500 | PASS |
| 27 | Fee-aware cash cap `cash/(E*(1+0.0013))` | `cash_size = cash / (E * (1 + costs.fee_rate))`; fee_rate=0.0013 frozen | Independent sizing computes same cap; cash never negative | PASS |
| 28 | Quantity floor to 0.000001 | `_floor_to_step(minimum, QUANTITY_STEP)` with ROUND_DOWN | Independent `_floor_to_step` matches exact quantity | PASS |
| 29 | Minimum notional `size * E >= 10.0 USDT` | Explicit `quantity * entry_price < MIN_NOTIONAL_USDT` skip | Exact boundary below skips / above enters with independent expected size | PASS |
| 30 | Effective risk at entry = size*(E-S_fill)/equity reported | `risk_amount = quantity * risk_per_unit`; `_q(risk_amount/equity)` | Independent exact evaluated risk matches ledger and remains <=1% | PASS |
| 31 | No leverage, shorting, pyramiding, averaging down; max one position | Long-only sizing, flat-only entry, single `position` state; cash cannot go negative | Registry/isolation and sizing/cash tests; multi-trade non-overlap | PASS |
| 32 | Gap-through-stop losses not assumed away, separately reportable | Full gap exit price/reference retained; net PnL/realized R reflect loss | Gap loss exceeds initial risk and realized R < -1; gap identifiable via exit_reference < initial_stop_trigger | PASS |
| 33 | Cost scenarios 34/50/96 bp round trip with components | `CostScenario` fields; import-time invariant asserts totals | Independent mapping, non-negative components, exactly matched rates | PASS |
| 34 | Fee 13 bp per side on notional | `fee_rate = 13/10000`; charged once on entry and exit notional | Independent fee recomputation on both legs each scenario | PASS |
| 35 | Adverse buy/sell once per leg; optimistic impact exactly zero | Entry/sell price rates; `_split_adverse_cost` preserves zero optimistic impact | Independent randomized optimistic sequence and exact fixture checks | PASS |
| 36 | Costs additive and applied once; no double-counting | `total_cost = fees + spread + slippage + impact`; net from cash notional | Ledger identities and component tolerance tests across all scenarios | PASS |
| 37 | Accounting identity `final_equity = initial_equity + sum(net_pnl)` | `reconciliation_ok` / residual computed on quantized Decimals; zero required | Independent reconciliation in single- and multi-trade tests | PASS |
| 38 | Intermediate cash/accounting cannot be concealed by final identity | Per-event cash updates use exact executed notional and fees; equity curve recorded per bar | Independent per-trade equity-curve cash transition checks | PASS |
| 39 | Entry/exit timestamps and ordering | Signal close_time vs next bar open_time; exit execution timestamps stored | Independent timestamp assertions; entry > signal, exit after entry | PASS |
| 40 | Gross PnL, fees, costs, realized R, holding bars, exit reason reported | All `Trade` fields populated and exported via `iter_trade_dicts()` | Independent recomputation of gross, fees, total cost, net, effective risk | PASS |
| 41 | Completed bars only; no future bar leakage | Validation rejects `is_closed=False`; indicators slice `<= index`; signal uses completed bar | Incomplete candle rejected; future mutation preserves earlier signal/trade/curve | PASS |
| 42 | No current/future leakage into signal/position management | `prior_high` excludes t; current bar high never used in entry; trend uses current completed close | Current high mutation does not change target; future mutation test | PASS |
| 43 | Data validation: symbol/timeframe/closed/UTC/OHLC/finite/volume | `_validate_candle()` checks BTCUSDT, H4, closed, UTC-aware, finite positive prices, non-negative volume, OHLC consistency | Malformed candle table tests cover every rejection branch | PASS |
| 44 | Duplicate/out-of-order/missing interval/insufficient history rejection | `validate_candles()` checks min length, ordering, exact 4h delta, duplicate delta | Independent validation edge tests for all cases | PASS |
| 45 | Non-UTC and naive timestamp rejection | `utcoffset() != timedelta(0)` rejects naive/nonzero offset | Independent naive/non-UTC tests | PASS |
| 46 | Empty/single-bar input failure safely | Minimum length check raises `ValueError` before processing | Independent validation tests for `[]` and one bar | PASS |
| 47 | Long sequences with repeated signals and position state reset | Loop clears `position`/`pending_*`; no overlapping entries; new signals after exit bars | Multi-trade fixture produces 4 trades across time/target exits with non-overlap and ledger reconciliation | PASS |
| 48 | Result deterministic across repeated runs | Pure function, no randomness/clock/global mutable state | Independent deterministic-style fixture checks and Stage 3AQ determinism test | PASS |
| 49 | Isolation from production registry, DEMO/LIVE, DB/network/filesystem | Imports only stdlib + schema; no registry import; no IO | `test_independent_isolation_and_source_dependencies`; source scan for forbidden deps | PASS |
| 50 | No Stage 3AL/3AM/Donchian reuse or modifications | Standalone module; protected-path diff empty | Source scan excludes `stage3al`, `donchian`, DB/HTTP libs; git diff check | PASS |

## 2. Threshold-boundary summary

| Boundary | Expected | Verified |
|---|---|---|
| `close == 0.96 * prior_high_30` | Pass | Passes; `+0.000001` fails |
| `close == close[t-1]` | Fail | Fails; `+0.000001` passes |
| `SMA[t] == SMA[t-30]` | Uptrend false | False even when `close > SMA` |
| `close == SMA200[t]` | Uptrend false | False with positive slope |
| `target == E * 1.02` | Pass | Passes; `-0.000001` expires |
| `low == S_trigger` | Stop | Stop fills at trigger |
| `open == S_trigger` | Stop at open | Stop logic uses `<=`; tested gap open below and equality semantics |
| `close == target_price` | Target exit | Schedules exit next open |
| `bars_held == 60` | Time exit | No schedule at 59; scheduled at 60; fills next open |
| `size * E == 10.0` | Allowed | Exact threshold below skips; above enters |
| `S_trigger <= 0` | Expire | Non-positive stop skips entry |

## 3. Conclusion

Every frozen Stage 3AP rule is represented in the corrected Stage 3AQ
implementation with independent synthetic verification. The implementation matches
the frozen specification. The only non-blocking observations are the documented
stop-trigger price-quantum interpretation, the Stage 3AS obligation to report
gap-through stop losses separately using the ledger fields, and the historical
Stage 3AQ pre-correction hash note recorded in the main audit report.
