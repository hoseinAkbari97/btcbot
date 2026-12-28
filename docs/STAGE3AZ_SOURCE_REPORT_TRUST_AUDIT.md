# Stage 3AZ Source-Report Trust Audit (R2)

## Decision for R2

**STAGE3AX-R2 is independently verified RESOLVED for the original exploit, with
three new Stage 3AZ residual issues (F1, F3, F4).** No caller-supplied claim
that is consumed by combined gates or combined evidence can bypass independent
reconstruction from validated scenario evidence. However, non-finite floats are
accepted in report fields (F1), unvalidated regime context metric fields and
extra keys are republished (F3), and schema/aliasing gaps remain (F4).

## Audited source locations

- `backend/app/services/backtest/stage3as/integrity.py:974-979` —
  `_close_float` derived-float comparison (residual F1).
- `integrity.py:1271-1408` — `_validate_curve_ledger` and scenario curve replay
  (residual F2 belongs to the economic audit; curve is required for R2).
- `integrity.py:1457-1514` — `_validate_scenario_summaries`.
- `integrity.py:1516-1558` — `_validate_cost_sensitivity`.
- `integrity.py:1560-1614` — `_validate_ledger_audit`.
- `integrity.py:1616-1827` — `_validate_benchmark_row` and
  `_validate_benchmarks`.
- `integrity.py:1933-2028` — `_validate_regime_analysis` (residual F3).
- `integrity.py:2029-2101` — `_validate_artifact_provenance` (residual F4).
- `integrity.py:2116-2268` — `validate_source_artifact`, including independent
  recomputation of scenario returns, risk flag, candidate return, ledger,
  benchmarks, gap report, and regime report.
- `backend/app/services/backtest/stage3as/harness.py:480-695` —
  `combine_period_results` validates both complete source artifacts before
  derivation and consumes only validated/recomputed fields.
- `backend/app/services/backtest/stage3as/gates.py:78-330` —
  gate thresholds and decision precedence consume recomputed `GateMetrics`.

## Original Stage 3AX reproduction vs. Stage 3AY remediation

The original Stage 3AX exploit mutated source-report claims
(`statistics.scenario_summaries.base.net_return=999`,
`statistics.risk_limits_ok=false`, `ledger_audit.base.ok=false`, benchmark
return `-999`, candidate curve final equity `1`) and `combine_period_results`
accepted and published the forged return. In Stage 3AZ, fresh synthetic
fixtures recreate every field family independently. All 25 tampered variants in
`test_r2_tampered_source_report_claims_rejected` are applied to both the
development and validation artifacts and rejected before combination:

| Source-report family | Stage 3AZ independent attack(s) | Outcome |
| --- | --- | --- |
| `scenario_summaries` | forged `net_return`, forged `final_equity`, missing key, extra key | Rejected; returns are recomputed from canonical scenario evidence (`integrity.py:1457-1514`). |
| `risk_limits_ok` | flipped aggregate boolean | Rejected; recomputed from all three scenario trade lists (`integrity.py:2183-2185`). |
| `ledger_audit` | forged `ok`, forged replayed cash, forged errors, forged by-scenario trade count | Rejected; schema, counts, booleans, errors, and replayed final cash must match scenario evidence (`integrity.py:1560-1614`). |
| `benchmarks` | forged full return, negative reference price, forged alias return, forged exposure fraction | Rejected; benchmark rows are recomputed from frozen reference/fill/fee/cost arithmetic and base exposure (`integrity.py:1616-1827`). |
| `mark_to_market_curve` | forged scenario curve cash, forged candidate curve cash, forged final curve cash | Rejected; curve schema/timestamps/balances and ledger replay are checked (`integrity.py:1271-1408`, `2116-2268`). |
| Other source claims | forged candidate net return/final equity/trade count/decision; tampered trades/events; gap report; regime half-year net PnL | Rejected on both sides. |

Source `gates` and `gate_metrics` are ignored, not trusted:
`test_r2_source_gates_and_gate_metrics_are_ignored_not_consumed` replaces them
with forged favorable/failing values, validates both artifacts, and proves the
combined gates and decision are byte-for-byte identical to the baseline.

## Combined-period processing

`combine_period_results` (`harness.py:480-695`) validates both complete
artifacts via `validate_source_artifact` before creating any pooled statistic
or gate metric. The combined decision uses recomputed values:

- scenario returns chain independently recomputed source scenario returns;
- candidate and benchmark returns are recomputed from validated evidence;
- `risk_limits_ok` is `and` of recomputed source risk flags;
- `ledger_ok` and `pooled_monetary_reconciles` are recomputed;
- source-period decisions are derived as `INCONCLUSIVE` from the validated
  artifact contract, not copied from raw claims;
- source `gates`, `gate_metrics`, `repository_commit`, and unused report fields
  are not consumed.

`test_combined_processing_reconciles_scaled_validation_and_pools` exercises a
60-trade (40 development + 20 validation) synthetic pair, verifies validation
monetary scaling by development ending equity, pooled/chained final equity
reconciliation, scenario/benchmark chaining tolerances (`<= 1e-14`), all gate
statuses, and `json.dumps(..., allow_nan=False)`. `test_combined_output_is_deterministic_and_isolated`
proves source mutation after combination does not alter a returned result.
`test_r2_ignored_statistics_and_extra_nested_keys_do_not_influence_combined_output`
proves forged ignored statistics, `exposure`, extra ledger, and extra
cost-sensitivity keys do not enter combined output.

## New Stage 3AZ residual findings for R2

### STAGE3AZ-F1 (Medium) — non-finite floats accepted by `_close_float`

`integrity.py:974-979` computes `abs(float(observed) - expected) > 1e-15`.
For `NaN`, this comparison is false, so NaN passes every `_close_float` check:
scenario summary `net_return`, candidate `net_return`, benchmark
`total_return`, cash `max_drawdown`, regime half-year
`gross_expectancy_bp`, and ignored trade report floats. Most are overwritten
with recomputed values in combined output, but acceptance itself violates the
strict finite-number contract, and regime context NaN is republished (F1/F3).
`test_r2_nan_in_source_report_fields_must_be_rejected` (strict xfail, 6 cases)
reproduces this; `test_r2_regime_context_forgery_is_accepted_and_published`
shows NaN acceptance and strict-JSON failure risk.

### STAGE3AZ-F3 (Medium) — unvalidated regime context metrics/extra keys

`_validate_regime_analysis` (`integrity.py:1933-2028`) checks schema, counts,
gross/net/cost sums, `net == gross - cost`, and numeric `win_rate` range for
trend/volatility/combined context rows, but does not recompute or constrain
`gross_expectancy_bp` or `net_expectancy_r`, does not validate group names,
and accepts extra top-level regime keys. These values are republished verbatim
in `combined["regime_analysis"]["period_context_reports"]`.
`test_r2_regime_context_forgery_is_accepted_and_published` directly reproduces
forged `gross_expectancy_bp=999999`, string `net_expectancy_r="not-a-number"`,
`win_rate=0.999`, and extra top-level key; the strict-xfail
`test_r2_regime_context_metrics_must_be_rejected_when_forged` records the
required hardening.

### STAGE3AZ-F4 (Low) — schema strictness and TOCTOU alias

`_validate_artifact_provenance` uses subset checking for required top-level
keys, so extra top-level artifact keys are accepted; `decision` membership is
tested before exact `str` type, allowing a `str` subclass; extra keys inside
`statistics.trade`, `statistics.cost_sensitivity`, and `ledger_audit` are
ignored/accepted. `validate_source_artifact` returns the raw
`regime_analysis` mapping in `ValidatedSourceArtifact.regime_analysis`, so
mutating the input after validation changes the validated object's reference
(though `combine_period_results` validates and deep-copies output within one
call). Reproduced by
`test_r2_extra_top_level_key_and_decision_str_subclass_accepted_schema_gap`,
`test_toctou_aliasing_of_regime_analysis_and_output_isolation`, and
`test_r2_ignored_statistics_and_extra_nested_keys_do_not_influence_combined_output`.

## Residual limitations

Benchmark reference prices are validated for positivity and exact internal
arithmetic against frozen cost formulas, but cannot be compared with the
original first/last candle without re-reading market data. Regime
trend/volatility context grouping cannot be independently recomputed without
candles; only the half-year section is recomputed from canonical trades. These
boundary limitations do not permit the original forged-summary bypass, but
F2/F3 above show additional unbound evidence that must be addressed before
evaluation authorization.
