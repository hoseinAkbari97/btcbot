# Stage 3AR — Test Quality Audit

**Candidate:** `btcusdt_4h_trend_pullback_continuation_v1` v1.0.0  
**Stage 3AQ tests:** `backend/tests/test_stage3aq_trend_pullback_continuation.py` (41 tests, SHA-256 `dc1e77bbd96b52029d87339f9a565e2a7cc97c61437ebad1971b8ac29502deb8`)  
**Stage 3AR independent tests:** `backend/tests/test_stage3ar_independent_audit.py` (23 tests, SHA-256 `fafce6d8737cb0c622958bdd90e11b2c491cfbc2fd1042a393a992e04d8464ff`)  
**Decision:** PASS

## 1. Review of the original 41 Stage 3AQ tests

All 41 tests are deterministic, synthetic-only, and independent of test ordering.
They genuinely exercise the main Stage 3AQ branches:

- frozen metadata and cost totals;
- production registry absence;
- SMA/ATR basic definitions;
- current-bar exclusion in prior high;
- warm-up boundary and composite signal;
- strict pullback, stabilization, and target thresholds;
- entry timing/price;
- target-skip, exact target exit, stop definition, stop equality, gap stop;
- same-bar stop/target precedence and gap stop versus pending target exit;
- trend exit, time exit boundary, no same-bar re-entry, non-overlapping positions;
- warm-up, missing/duplicate/out-of-order, OHLC, non-UTC/non-closed/wrong-symbol
  validation;
- sizing caps, fee-aware cash, minimum notional, end-of-data liquidation;
- ledger reconciliation, cost component mapping, determinism, future mutation,
  equity-curve boundaries.

### Weaknesses identified

1. Several expected values depend on module constants/helpers or simple shared
   expressions rather than independent recomputation (e.g. stop expected using
   `entry_signal()`'s ATR, boundary checks calling the same helper functions).
2. The original suite has no multi-trade long-sequence test with intermediate
   equity-curve cash verification.
3. Exact minimum-notional threshold behavior, risk-cap-specific expected quantity,
   and effective-risk formula are not independently recomputed with an exact
   boundary fixture.
4. Full-series threshold checks for exact 4% pullback, close/SMA strictness, slope
   strictness, and exact `E * 1.02` feasibility are weaker or split across helper
   calls.
5. Gap-stop loss magnitude beyond initial risk is not explicitly asserted.
6. No test of all three scenarios' cost components against nominal rate mapping
   within rounding tolerance.
7. No independent test that future mutation after an actual completed trade leaves
   the whole trade and earlier equity curve unchanged.

No test was removed, skipped, weakened, or modified to obtain a pass. Existing
Stage 3AQ tests remain frozen at their original hash.

## 2. Independent Stage 3AR test suite

The independent suite deliberately implements its own `_sma`, `_atr`, `_prior_high`,
`_q`, `_floor_to_step`, and sizing calculations from the frozen formulas. It uses
only `CandleData`/`Timeframe` schema objects, Decimal arithmetic, and synthetic
fixtures. No strategy indicator helper generates expected values.

Independent tests added:

1. `test_independent_indicator_values_and_signal_time` — exact SMA200 values,
   ATR20 value, prior high, signal timestamp.
2. `test_independent_threshold_boundaries` — exact pullback, stabilization, and
   minimum-target boundaries.
3. `test_independent_sizing_stop_and_entry_execution` — independent entry price,
   stop trigger/fill, quantity, risk, timestamps.
4. `test_independent_accounting_reconciles_from_fills` — all three cost scenarios,
   entry/exit fees, net/gross, component non-negativity, final identity.
5. `test_independent_cost_scenario_mapping_and_non_negative_components` — frozen
   scenario totals and components.
6. `test_independent_optimistic_impact_is_always_zero` — deterministic randomized
   synthetic sequences confirm optimistic impact stays zero.
7. `test_independent_entry_bar_stop_and_gap_stop` — entry-bar stop, gap open fill.
8. `test_independent_target_timing_and_stop_precedence` — next-open target, same-bar
   stop precedence, no intrabar target fill.
9. `test_independent_trend_break_exit_next_open` — trend exit timing and price.
10. `test_independent_time_exit_boundary_and_end_of_data` — 59/60 boundary and final
    close liquidation.
11. `test_independent_lookahead_mutation` — future mutation preserves completed
    signal and entry decision; current high cannot alter target.
12. `test_independent_planned_risk_and_minimum_notional_boundary` — exact planned risk
    on non-round equity and small-equity skip/pass.
13. `test_independent_validation_edge_cases` — empty/single/short input, missing,
    duplicate, out-of-order, close-time malformed and dataset-style tolerance,
    off-grid timestamps, naive/non-UTC.
14. `test_independent_malformed_candle_values_are_rejected` — symbol/timeframe/
    closed/price/volume/OHLC branches.
15. `test_independent_isolation_and_source_dependencies` — registry absence,
    metadata hash, forbidden source dependencies.
16. `test_independent_prior_high_exact_window_and_uptrend_strictness` — t-31/t-30/t
    window boundaries and strict slope/close-over-SMA failures.
17. `test_independent_entry_signal_exact_thresholds_in_full_series` — full-series
    exact 4% pullback and strict stabilization.
18. `test_independent_target_feasibility_boundary_and_nonpositive_stop` — exact
    `target == E * 1.02` pass, below skip, non-positive stop skip.
19. `test_independent_sizing_caps_effective_risk_and_notional_boundary` — exact
    exposure-bound and risk-bound quantities, effective risk, exact 10 USDT boundary.
20. `test_independent_multi_trade_intermediate_accounting_and_state_reset` — four-trade
    long sequence, non-overlap, per-entry/exit cash transitions, final reconciliation.
21. `test_independent_gap_loss_visible_and_no_same_bar_reentry_after_stop` — gap loss
    exceeds initial risk and realized R < -1; stop no same-bar reentry and later
    state reset.
22. `test_independent_cost_component_rates_within_rounding_tolerance` — all scenario
    components match nominal rates within tolerance; fees exact.
23. `test_independent_future_mutation_preserves_completed_trade_and_curve` — complete
    trade and equity curve preserved when all later bars are mutated.

Result: **23/23 passed**, deterministically and without test-order dependence.

## 3. Verification commands and results

Single-worker execution (no xdist/parallel options):

```bash
.venv/bin/python -m pytest \
  backend/tests/test_stage3aq_trend_pullback_continuation.py \
  backend/tests/test_stage3ar_independent_audit.py \
  backend/tests/test_stage3aj_preregistration.py \
  backend/tests/test_stage3aj_v101_amendment.py \
  backend/tests/test_stage3al_btcusdt_4h_donchian_55_20.py \
  backend/tests/test_stage3am_harness_audit.py \
  -o addopts='' -q -p no:xdist
# 135 passed (41 Stage 3AQ + 23 Stage 3AR + 71 related Stage 3AJ/3AL/3AM)

.venv/bin/ruff check \
  backend/app/services/backtest/stage3aq \
  backend/tests/test_stage3aq_trend_pullback_continuation.py \
  backend/tests/test_stage3ar_independent_audit.py
# All checks passed!

.venv/bin/ruff format --check \
  backend/app/services/backtest/stage3aq \
  backend/tests/test_stage3aq_trend_pullback_continuation.py \
  backend/tests/test_stage3ar_independent_audit.py
# 4 files already formatted

.venv/bin/mypy backend/app/services/backtest/stage3aq
# Success: no issues found in 2 source files
```

No historical dataset, backtest, performance report, quarantine period, or
untouched-test period was accessed during testing.

## 4. Conclusion

The combined 64 Stage 3AQ + Stage 3AR tests provide credible independent coverage of
frozen behavior, exact boundaries, execution/accounting identities, lookahead
integrity, validation failure modes, and isolation. Test quality is **PASS**.
