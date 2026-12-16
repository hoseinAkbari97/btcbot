# Stage 3AQ — Spec-to-Code-to-Test Traceability

**Candidate:** `btcusdt_4h_trend_pullback_continuation_v1` v1.0.0  
**Frozen authority:** `docs/research/stage3ap/preregistration.json`  
**Preregistration SHA-256:** `a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484`  
**Implementation:** `backend/app/services/backtest/stage3aq/btcusdt_4h_trend_pullback_continuation.py`  
**Tests:** `backend/tests/test_stage3aq_trend_pullback_continuation.py`

All implementation references below are in the Stage 3AQ module unless stated otherwise. All tests are synthetic and deterministic.

## 1. Requested 25-area coverage matrix

| # | Area | Frozen rule / requirement | Implementation | Test(s) |
|---:|---|---|---|---|
| 1 | Identity and version | Strategy id `btcusdt_4h_trend_pullback_continuation_v1`, version `1.0.0`, frozen preregistration hash | `STRATEGY_ID`, `STRATEGY_VERSION`, `PREREGISTRATION_SHA256` | `test_frozen_metadata_and_cost_scenarios` |
| 2 | Cost scenarios | 34 / 50 / 96 bp round trip with separate fee, half-spread, slippage, impact | `OPTIMISTIC_COSTS`, `BASE_COSTS`, `CONSERVATIVE_COSTS`, `CostScenario`, import-time invariant | `test_frozen_metadata_and_cost_scenarios`, `test_cost_scenarios_preserve_component_mapping`, `test_custom_cost_scenario_is_represented_not_silently_replaced` |
| 3 | Isolation | Not registered in production/DEMO/LIVE; no production registry mutation | Standalone module; no registry import | `test_strategy_is_not_registered_in_production_registry` |
| 4 | SMA200 | Simple mean of current and 199 prior closes; requires `t >= 199` | `sma()` | `test_sma_and_atr_definitions` |
| 5 | ATR20 | Simple mean of 20 true ranges; requires `t >= 20` | `atr()` | `test_sma_and_atr_definitions` |
| 6 | Prior 30-bar high | Maximum high over `[t-30, t-1]`; current bar excluded | `prior_high()` | `test_prior_high_excludes_current_bar` |
| 7 | Uptrend regime | `close[t] > SMA200[t]` and `SMA200[t] > SMA200[t-30]` | `is_uptrend()`, `entry_signal()` | `test_trend_requires_positive_slope_and_close_above_sma`, `test_pullback_without_positive_trend` |
| 8 | Pullback threshold | `close[t] <= 0.96 * prior_high_30[t]` | `is_pullback()`, `PULLBACK_FRACTION` | `test_pullback_threshold_boundary` (exact 0.96 passes, 0.96000001 fails) |
| 9 | Stabilization | `close[t] > close[t-1]`, strict | `is_stabilization()` | `test_stabilization_is_strict`, `test_unconfirmed_stabilization_does_not_signal` |
| 10 | Warm-up | First eligible signal index `t = 229`; at least 231 bars for a fill | `WARMUP_BARS`, `entry_signal()`, `validate_candles()` | `test_warmup_boundary_and_signal`, `test_insufficient_warmup_is_rejected` |
| 11 | Composite signal | All five entry conditions must hold together | `entry_signal()` | `test_positive_trend_without_qualifying_pullback`, `test_pullback_without_positive_trend`, `test_unconfirmed_stabilization_does_not_signal` |
| 12 | Entry timing and fill | Signal at close `t`, fill at `open[t+1]`, adverse buy cost, price quantized `0.000001` | `run_backtest()` pending-entry block | `test_entry_timing_and_fill_price` |
| 13 | Minimum target move | `target_price >= E * 1.02`, inclusive, else signal expires | `passes_minimum_target()`, `MIN_TARGET_GROSS_MOVE` | `test_minimum_target_boundary`, `test_entry_skipped_when_remaining_target_move_below_two_percent` |
| 14 | Target exit | Completed close at or above fixed target exits next open with adverse sell cost and fee | Pending-exit block, `target` branch | `test_exact_target_close_triggers_next_open_exit` |
| 15 | Initial stop | `S_trigger = E - 2.0 * ATR20[t]`; fixed at entry | Entry block, `STOP_ATR_MULTIPLE` | `test_stop_is_entry_fill_minus_two_times_signal_atr` |
| 16 | Stop equality | Low or open at `S_trigger` triggers the stop | Intrabar stop block | `test_stop_equality_triggers_stop` |
| 17 | Gap-through stop | Open below `S_trigger` fills at that open, not at the stop | Intrabar stop block `raw_exit` logic | `test_stop_gap_through_fills_at_open` |
| 18 | Same-bar precedence | Stop wins when stop and target both occur on the same bar | Stop evaluated before close-based scheduling; `exited_this_bar` guard | `test_stop_wins_when_stop_and_target_occur_on_same_bar` |
| 19 | Stop vs pending exit | Gap through stop at the next open overrides a scheduled target exit | Pending-exit block stop priority | `test_gap_stop_wins_over_pending_target_exit` |
| 20 | Trend-break exit | Completed close below SMA200 exits next open | `trend_break` branch | `test_trend_break_exit` |
| 21 | Time exit | `bars_held >= 60` at completed close exits next open | `MAX_HOLDING_BARS`, `time_exit` branch | `test_time_exit_boundary_at_sixty_bars` |
| 22 | Position constraints | No same-bar re-entry, no overlapping positions, no pyramiding | `exited_this_bar`, `position`, `pending_entry` guards | `test_no_same_bar_reentry_after_stop`, `test_no_overlapping_positions_when_signal_recurs_while_open` |
| 23 | Continuity validation | Reject insufficient warm-up, missing bars, duplicates, out-of-order timestamps | `validate_candles()` | `test_insufficient_warmup_is_rejected`, `test_missing_bar_is_rejected`, `test_duplicate_and_out_of_order_timestamps_are_rejected` |
| 24 | Candle contract validation | BTCUSDT and 4h only; closed bars; UTC-aware timestamps; valid OHLC; finite values | `_validate_candle()`, `validate_candles()` | `test_invalid_ohlc_is_rejected`, `test_non_utc_and_non_closed_and_wrong_symbol_are_rejected` |
| 25 | Sizing and cash | 1% planned risk, 50% exposure cap, fee-aware cash cap, 10 USDT minimum, quantity step `0.000001`, no negative cash, end-of-data liquidation | Sizing block, `MIN_NOTIONAL_USDT`, `MAX_EXPOSURE_FRACTION`, `PLANNED_RISK_FRACTION`, final-bar liquidation | `test_position_sizing_risk_limit_and_exposure`, `test_risk_cap_binds_with_wide_bars`, `test_exposure_cap_binds_with_narrow_atr`, `test_fee_aware_entry_never_exceeds_cash`, `test_minimum_notional_skips_entry`, `test_end_of_data_liquidation` |

## 2. Explicit ledger, determinism, and lookahead tests

| Requirement | Implementation | Test(s) |
|---|---|---|
| Auditable trade ledger with timestamps, reference vs execution prices, size, stop, target, all cost components, net PnL, initial risk, R-multiple, holding period, exit reason | `Trade`, `iter_trade_dicts()` | `test_trade_ledger_reconciliation_and_cost_components` |
| Costs applied exactly once and components additive | Entry/exit fill and fee logic; `total_cost = fees + spread + slippage + impact` | `test_trade_ledger_reconciliation_and_cost_components`, `test_cost_scenarios_preserve_component_mapping` |
| `final_equity = initial_equity + sum(net_trade_pnl)` | `RunResult.reconciliation_ok`, residual | `test_trade_ledger_reconciliation_and_cost_components` |
| Determinism | Pure function, no randomness or global state | `test_deterministic_results_across_repeated_runs` |
| No lookahead | Signals use only bars up to `t`; no future mutation may change a completed decision or earlier trade | `test_future_mutation_does_not_change_completed_signal_or_earlier_trade` |
| Equity curve boundaries | Curve starts at initial equity and ends at final equity | `test_equity_curve_starts_and_ends_at_accounting_boundaries` |

## 3. Explicit threshold-boundary cases

- Pullback: exactly `0.96 * prior_high_30` passes; `+0.000001` fails.
- Stabilization: equal close fails; `+0.000001` passes.
- Minimum target: exactly `E * 1.02` passes; `E * 1.02 - 0.000001` fails.
- Stop: low exactly at `S_trigger` triggers.
- Target: close exactly at `target_price` triggers.
- Time exit: no exit at `bars_held = 59`; exit scheduled at `bars_held = 60`, filled next open.

## 4. Not covered by Stage 3AQ

- No historical dataset load or evaluation.
- No performance metrics, returns, drawdowns, win rates, or edge claims.
- No optimization or parameter search.
- No DEMO/LIVE behavior.
- No venue-specific fill simulation beyond the frozen cost model.
