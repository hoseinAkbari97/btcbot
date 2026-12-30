# Stage 3BB — Regime Context Audit

## Verdict

**STAGE3AZ-F3 independently verified RESOLVED** (subject to the same
caller-supplied-candle provenance limitation documented in the F2 audit).

## Audited implementation

- `backend/app/services/backtest/stage3as/integrity.py:2844`
  `_validate_regime_analysis`: exact regime schema and frozen group vocabulary;
  derived half-year and context rows recomputed from canonical trades; exact
  derived metric comparison (`gross_pnl_before_costs`, `net_pnl`,
  `total_cost`, `gross_expectancy_bp`, `net_expectancy_r`, `win_rate`,
  `entry_notional_sum`, `planned_risk_sum`, `win_count`, `trade_count`);
  aggregate planned-risk equality permits only the documented 6-decimal
  row-rounding accumulation bound `0.000001 * number_of_groups`.
- `_validate_regime_against_candles` recomputes note, definitions, and all
  trend/volatility/combined sections from authoritative candles and compares
  exactly.
- Validated regime data is freshly deep-copied/detached; `ValidatedSourceArtifact`
  is frozen.
- `backend/app/services/backtest/stage3as/harness.py:690` combined regime
  output re-derives `by_calendar_half_year` from combined trades and publishes
  validated per-period context reports.

## Independent derivation

`backend/tests/_stage3bb_independent_fixtures.py` independently computes
SMA200 slope, ATR20, regime labels, and calendar half-year from raw candles and
trade timestamps (`independent_sma`, `independent_atr`,
`independent_regime_label`, `independent_half_year`).
`_independent_summary_row` independently recomputes every summary metric.

## Independent attacks and results

| Attack | Test | Result |
| --- | --- | --- |
| Independent regime sections vs recomputation from candles/trades | `test_stage3bb_f3_regime_independently_derived_from_candles` | exact match |
| Forged note, definitions, wrong-period half-year, arbitrary group name | `test_stage3bb_f3_regime_tampering_and_schema_attacks_rejected` | rejected |
| Forged `gross_expectancy_bp`, `net_expectancy_r`, `win_rate`, `trade_count` | same | rejected |
| `NaN` / `Infinity` in regime metrics | same | rejected |
| Extra/missing keys, bool as `win_rate` | same | rejected |
| `str` subclass note | `test_stage3bb_f3_regime_str_subclass_rejected` | rejected |
| Regime labels inconsistent with modified candle evidence | `test_stage3bb_f3_regime_inconsistent_with_candle_evidence_rejected` | rejected |
| Detachment from raw source; combined half-year re-derived; falsified source rejected by combine | `test_stage3bb_f3_regime_detached_and_combined_half_year_rederived` | verified |

Positive control: the clean synthetic regime analysis validates and every
independently computed row matches.

## Which values are independently derived?

All published regime metrics, group names, counts, labels, note, and
definitions are independently recomputed from canonical trades and
authoritative candles and compared exactly. Unsupported caller-supplied values
cannot influence gates, evidence, or reports; a forged value is rejected rather
than ignored.

## Residual limitation

Regime labels are recomputed from the supplied authoritative candles. If a
caller forges both the candles and the artifact consistently, the regime
evidence matches the forged candles. This is the same provenance root issue in
the F2 audit, not a regime-validation defect.
