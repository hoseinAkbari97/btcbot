# Stage 3BB — Mark-to-Market and Drawdown Audit

## Verdict

**STAGE3AZ-F2's original mark-rewrite exploit is verified RESOLVED**: curve
marks are now bound to `q(quantity * candle.close)` and cannot be rewritten
without changing candle close evidence. **However, the marks are derived from
caller-supplied candles with no independent provenance anchor** (see
`docs/STAGE3BB_AUTHORITATIVE_CANDLE_PROVENANCE_AUDIT.md`), so market-price
provenance is not independently authenticated.

## Frozen marking convention (source inspection)

- Bars are 4h BTCUSDT bars on the frozen split grid.
- Open position at bar `b` uses only the bar `close` price:
  `position_value == q6(quantity * candle.close)` with `q6` = 6 decimal places
  `ROUND_HALF_UP`.
- Flat bars report `position_value == 0`.
- `equity == cash + position_value` (6dp) on every bar; final cash and final
  equity must reconcile.
- `max_drawdown` uses `peak = max(initial_equity=1000, prior equity)` and
  `worst = max(worst, (peak - equity) / peak)`.
- Source: `backend/app/services/backtest/stage3as/integrity.py:1893`
  `_validate_curve_ledger` (open-mark equality at line 1946);
  `backend/app/services/backtest/stage3as/integrity.py:2461`
  `_validate_benchmarks` (benchmark first-candle open / final-candle close
  references); `backend/app/services/backtest/stage3as/integrity.py:1994`
  event signal-close binding at line 2021.
- Maker/taker costs, quantity rounding, fees and PnL are re-derived in
  `_validate_curve_ledger` and trade validators, not trusted from curve rows.

## Independent reconstruction

`backend/tests/_stage3bb_independent_fixtures.py`:

- `independent_curve_and_drawdown(candles, trades)` rebuilds, with explicit
  `Decimal` arithmetic, every bar row: cash, `q6(quantity * candle.close)`
  position value, equity, and maximum drawdown.
- `independent_trade_identities(trade)` independently recomputes notional,
  entry/exit fees, gross PnL, total cost, and net PnL.

Tests compare these independent values with the artifact and validated result.
No implementation helper is used for the expected values.

## Verified attacks and positive controls

| Case | Test | Result |
| --- | --- | --- |
| Profitable long: cash, holdings, quantity, gross, fees, net, equity, marks, drawdown | `test_stage3bb_f2_independent_cash_holdings_equity_and_drawdown` | exact match |
| Losing gap-stop trade; G7 = FAIL and drawdown > 0.40 | `test_stage3bb_f2_gap_stop_loss_and_g7_independent` | exact match |
| Open-position mark sequence `q6(quantity * close)` | `test_stage3bb_f2_independent_cash_holdings_equity_and_drawdown` | exact match, open rows > 0 |
| Rewrite open mark to `1.000000`, cash, equity, scenario copy, truncated curve, duplicate timestamp, bad timestamp, `max_drawdown`, exposure metadata | `test_stage3bb_f2_mark_cash_equity_and_g7_mutations_rejected` | all rejected |
| Self-consistent forged embedded close + recomputed digest | `test_stage3bb_f2_self_consistent_embedded_closes_forgery_rejected_by_candles` | rejected |
| Post-validation mutation of artifact/trades/regime/candle | `test_stage3bb_f2_post_validation_mutation_isolated` | validated result detached/frozen; candle mutation raises `ValidationError` |
| Forged mark that should suppress drawdown/change G7 | same mutation test | rejected |

## G7 chain reconstruction

Chain: authoritative candle evidence (close) -> validated trade quantity and
lifecycle -> replayed curve `position_value = q6(quantity * close)` ->
equity curve -> `_curve_drawdown` / `_max_drawdown_from_curve` -> gate G7
observed `max_drawdown` -> gate status -> decision.

- `test_stage3bb_f2_gap_stop_loss_and_g7_independent` independently computes
  the crash-series drawdown and checks `G7.status == "FAIL"` and
  `G7.observed_value == expected_drawdown`.
- Every intermediate mark/report field is re-derived from evidence inside
  `validate_source_artifact`, so changing a report mark without changing
  candle close evidence is rejected.
- **Caveat:** because the candle close evidence is caller-supplied and not
  anchored to an independent dataset identity, an attacker controlling both
  the artifact and the candle sequence can still select a different G7/decision
  (see provenance audit). The chain is internally derived, but its root is not
  independently authenticated.

## Combined-period behavior

`test_stage3bb_f2_combined_period_independent_reconstruction` independently
rebuilds the combined curve: development rows unscaled; validation rows scaled
by `development_final / 1000`; pooled net PnL summed; combined final equity
equals chained equity; combined max drawdown re-derived from the combined curve.
All match the artifact output.

`test_stage3bb_f2_combined_accepts_forged_source_and_changes_g7_and_decision`
confirms the provenance gap propagates: a forged development pair changes the
combined G7 from PASS to FAIL and changes the combined decision. That test
passes because the current implementation accepts the forged pair.
