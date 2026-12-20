# Stage 3AS — Specification Traceability

**Candidate:** `btcusdt_4h_trend_pullback_continuation_v1` v1.0.0  
**Frozen authority:** `docs/research/stage3ap/preregistration.json`  
**Preregistration SHA-256:** `a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484`  
**Harness:** `backend/app/services/backtest/stage3as/`  
**Tests:** `backend/tests/test_stage3as_harness.py`

All tests use deterministic synthetic candles only. No historical OHLCV rows are
loaded or evaluated.

## 1. Authority and frozen contract

| Requirement | Implementation | Independent test(s) |
|---|---|---|
| Verify frozen 3AP preregistration SHA-256 | `config.py` contract check; `harness.SOURCE_PATHS`; `metrics.py` imports | `test_preregistration_hash_and_candidate_contract` |
| Consume frozen Stage 3AQ candidate without changing behavior | `execution.FrozenCandidateAdapter`, `frozen_signal_provider`, `frozen_execution_engine` | `test_preregistration_hash_and_candidate_contract`, `test_no_lookahead_signal_is_unchanged_by_future_mutation` |
| No candidate registration in production/DEMO/LIVE | Research-only package; no registry mutation | `test_harness_is_not_registered_in_production_registry` |
| Record Stage 3AQ/3AR provenance | `config.STAGE3AQ_IMPLEMENTATION_COMMIT`, `STAGE3AQ_AUDIT_CORRECTION_COMMITS`, `STAGE3AR_TEST_COMMITS`, `STAGE3AR_AUDIT_COMMIT`; `reproducibility_manifest` | `test_reproducibility_manifest_declares_no_historical_evaluation` |
| Immutable/relaxation-resistant configuration | `EvaluationConfig.validate`, frozen `FROZEN_CONFIG_HASH` | `test_frozen_configuration_and_cost_scenarios`, `test_config_rejects_relaxation_or_unauthorized_changes` |

## 2. Cost scenarios

| Requirement | Implementation | Independent test(s) |
|---|---|---|
| Optimistic 13 fee + 2 half-spread + 2 slippage + 0 impact = 34 bp RT | Imported Stage 3AQ scenario revalidated against `FROZEN_COST_SCENARIOS` | `test_frozen_configuration_and_cost_scenarios`, `test_preregistration_hash_and_candidate_contract` |
| Base 13 + 5 + 5 + 2 = 50 bp RT | Base is frozen primary statistical scenario | Same tests; `test_evaluate_candles_rejects_forbidden_and_bad_primary_cost` |
| Conservative 13 + 15 + 15 + 5 = 96 bp RT | Imported and revalidated | Same cost tests |
| Execute all three scenarios | `evaluate_candles` loops over `COST_ORDER` | `test_evaluate_synthetic_fixture_is_deterministic_and_complete` |
| Cost monotonicity optimistic >= base >= conservative | `verify_cost_monotonicity`; G13 | `test_verify_cost_monotonicity_detects_inversion`, `test_g1_to_g14_individual_threshold_boundaries` |
| Costs may not be lowered or impact omitted | Import-time equality checks; ledger zero-impact check | `test_preregistration_hash_and_candidate_contract`, `test_evaluate_output_ledger_corruption_is_detected` |
| Applied once per leg and additive components | Independent replay from raw fill references through adverse fills/fees | `test_ledger_integrity_replays_cash_and_marks`, `test_evaluate_output_ledger_corruption_is_detected` |

## 3. Gates G1–G14

| Gate | Frozen requirement | Implementation | Independent test(s) |
|---|---|---|---|
| G1 | Data integrity and no-lookahead audit pass | `gates.build_gate_table`, `ledger_integrity`, `validate_evaluation_candles`, frozen adapter timing | `test_g1_to_g14_individual_threshold_boundaries`; `test_candle_validation_rejects_malformed_and_gapped_synthetic_inputs`; `test_no_lookahead_signal_is_unchanged_by_future_mutation` |
| G2 | >=60 total dev+val trades, >=20 validation, >=8 entry quarters; below => INCONCLUSIVE | `gates.py` G2 with 40/15 admissibility and 60/20/8 PASS floors; `SampleSize`; combined artifact population | `test_g2_sample_size_never_passes_below_floors`, `test_combine_period_results_offsets_validation_and_preserves_samples`, `test_overall_decision_precedence` |
| G3 | Gross expectancy point estimate >= 96 bp | `metrics.trade_statistics`; G3 | `test_g1_to_g14_individual_threshold_boundaries` (96 pass, below fail) |
| G4 | Gross lower 95% CI > 50 bp | Quarter-clustered bootstrap; G4 | `test_g1_to_g14_individual_threshold_boundaries` (>50 pass, =50 fail), `test_bootstrap_algorithms_match_independent_reference` |
| G5 | Base net expectancy > 0 and lower 95% CI > 0 | `trade_statistics`; G5 | `test_trade_statistics_independent_expected_values`, `test_g1_to_g14_individual_threshold_boundaries` |
| G6 | Net return > 0 at base and conservative costs | `scenario_summary`; G6 | `test_g1_to_g14_individual_threshold_boundaries`, `test_evaluate_synthetic_fixture_is_deterministic_and_complete` |
| G7 | Max drawdown <= 40% | `max_drawdown`; G7 | `test_daily_curve_returns_and_drawdown_independent_values`, `test_g1_to_g14_individual_threshold_boundaries` |
| G8 | Exposure <= 50%, risk <= 1%, one position, long-only, no leverage | `risk_limits_ok`; G8 | `test_exposure_benchmark_and_risk_limit_checks_independent`, `test_g1_to_g14_individual_threshold_boundaries` |
| G9 | Beat cash and exposure-matched BTC buy-and-hold net of costs | `build_benchmarks` (`buy_and_hold_risk_matched` + exposure alias); G9 | `test_exposure_benchmark_and_risk_limit_checks_independent`, `test_g1_to_g14_individual_threshold_boundaries` |
| G10 | Block and episode-clustered bootstrap agree on sign and significance; disagreement => INCONCLUSIVE | `portfolio_bootstraps`, `trade_statistics`; G10 | `test_bootstrap_algorithms_match_independent_reference`, `test_g1_to_g14_individual_threshold_boundaries` |
| G11 | No single trade > 50% gross winning dollars; top-3/ex-top-3 reported | `trade_statistics`; G11 | `test_trade_statistics_independent_expected_values`, `test_g1_to_g14_individual_threshold_boundaries` |
| G12 | >=2 of 4 folds non-negative; no fold > 75% total net P&L | `fold_statistics`; G12 | `test_fold_stability_independent_expected_values`, `test_g1_to_g14_individual_threshold_boundaries` |
| G13 | Net return non-increasing optimistic >= base >= conservative | `verify_cost_monotonicity`; G13 | `test_verify_cost_monotonicity_detects_inversion`, `test_g1_to_g14_individual_threshold_boundaries` |
| G14 | Independent audit reproduces accounting, fill, fee, metric identities | `ledger_integrity` over all scenarios; G14 | `test_ledger_integrity_replays_cash_and_marks`, `test_evaluate_output_ledger_corruption_is_detected`, `test_g1_to_g14_individual_threshold_boundaries` |

## 4. Statistics and reporting

| Requirement | Implementation | Independent test(s) |
|---|---|---|
| Gross expectancy = mean gross/notional in bp | `trade_statistics` | `test_trade_statistics_independent_expected_values` |
| Net expectancy = mean net/planned risk in R | `trade_statistics` | Same |
| Episode-clustered CI by entry quarter, 10,000 resamples, seed 20240101, 95% | `cluster_bootstrap_ci`, `trade_cluster` | `test_bootstrap_algorithms_match_independent_reference` |
| Stationary block bootstrap of daily returns, 28 days primary, 14/56 sensitivity | `stationary_block_bootstrap_ci`, `portfolio_bootstraps` | `test_bootstrap_algorithms_match_independent_reference`, `test_portfolio_bootstraps_report_primary_and_sensitivities` |
| Daily UTC curve and simple returns | `daily_equity_curve`, `daily_returns` | `test_daily_curve_returns_and_drawdown_independent_values` |
| Drawdown from initial equity, marks, and liquidation | `max_drawdown`, combined curve helper | `test_daily_curve_returns_and_drawdown_independent_values` |
| Concentration top-1/top-3/ex-top-3 and ex-top-3 PnL | `trade_statistics` | `test_trade_statistics_independent_expected_values` |
| Four equal sequential exit-bar folds, 2 non-negative, <=75% max share | `fold_statistics` | `test_fold_stability_independent_expected_values` |
| Half-year and trend/volatility regime reporting, no gate impact | `regime_analysis`, `half_year_trade_report` | `test_evaluate_synthetic_fixture_is_deterministic_and_complete`, `test_combine_period_results_offsets_validation_and_preserves_samples` |
| Gap-through stop reporting separate from normal stops | `gap_stop_report` | `test_gap_stop_and_end_of_fixture_ledger_are_reported`, `test_gap_stop_report_classifies_gap_versus_normal_stops` |
| Deterministic results | Fixed seeds, pure functions, no wall-clock/global randomness | `test_evaluate_synthetic_fixture_is_deterministic_and_complete`; hash-seed runs 1 and 999 |
| Reproducible machine artifact | `evaluate_candles` output, `reproducibility_manifest` | `test_evaluate_synthetic_fixture_is_deterministic_and_complete`, `test_reproducibility_manifest_declares_no_historical_evaluation` |

## 5. Decision rules and combination

| Requirement | Implementation | Independent test(s) |
|---|---|---|
| All gates must pass for PASS | `gates.build_gate_table` | `test_gate_table_passes_only_when_all_fourteen_pass` |
| Insufficient sample never PASS | G2 short-circuit to INCONCLUSIVE unless G1/G14 critical failure | `test_g2_sample_size_never_passes_below_floors`, `test_overall_decision_precedence` |
| Dependence disagreement => INCONCLUSIVE | G10 sign/significance comparison | `test_g1_to_g14_individual_threshold_boundaries`, `test_overall_decision_precedence` |
| Gate statuses are machine-readable with six required fields | `GateResult.to_dict` | `test_evaluate_synthetic_fixture_is_deterministic_and_complete` |
| Combine exact dev+val samples for G2 | `combine_period_results` with exact boundary/hash/label checks and bar offset | `test_combine_period_results_offsets_validation_and_preserves_samples`, `test_combine_period_results_rejects_wrong_labels_and_hashes` |
| Validation trade monetary values pooled on one capital base | Combined scaled pool; source ledgers preserved; final curve matches final equity | `test_combine_period_results_offsets_validation_and_preserves_samples` |

## 6. Data boundary and safety

| Requirement | Implementation | Independent test(s) |
|---|---|---|
| Reject quarantine/test/unknown/all periods before file access | `assert_period_authorized`, `run_authorized_evaluation` order | `test_period_and_calendar_boundaries`, `test_loader_rejects_forbidden_periods_before_any_file_access`, `test_authorized_entrypoint_rejects_forbidden_before_loading` |
| Reject mislabeled candles overlapping forbidden dates | `assert_candles_authorized`, `evaluate_candles` | `test_candle_authorization_rejects_forbidden_ranges_and_wrong_labels`, `test_evaluate_candles_rejects_forbidden_and_bad_primary_cost` |
| No default all-period evaluation command | Keyword-only `period` with no default; no all-period function | `test_no_default_all_period_entry_point_signature_requires_period` |
| No test-period authorization flag | `EvaluationConfig.test_period_authorization_enabled` must be false | `test_config_rejects_relaxation_or_unauthorized_changes` |
| Dataset identity verified without loading OHLCV rows | `dataset_metadata` hashes bytes and reads manifest metadata only | `test_dataset_metadata_has_no_ohlcv_row_load`, `test_reproducibility_manifest_declares_no_historical_evaluation` |
| Reject missing bars, duplicates, out-of-order, non-closed, invalid OHLC, insufficient warm-up | `validate_evaluation_candles` + frozen Stage 3AQ `validate_candles` | `test_candle_validation_rejects_malformed_and_gapped_synthetic_inputs` |
| One worker, RAM target <=4 GB, hard cap <=6 GB, no Docker/dependency change | `EvaluationConfig.validate`; harness config/manifest | `test_frozen_configuration_and_cost_scenarios`, `test_config_rejects_relaxation_or_unauthorized_changes`, `test_reproducibility_manifest_declares_no_historical_evaluation` |
| No historical performance evaluation in Stage 3AS | No invocation of historical loader/evaluation entry points in code or tests | `test_reproducibility_manifest_declares_no_historical_evaluation`; manifest confirmation |

## 7. Limitations and deferred work

Stage 3AS intentionally provides no test-period authorization and no historical
evaluation runner command. A future Stage 3AT must obtain separate authorization
before invoking `run_authorized_evaluation(period="development"|"validation")`
and `combine_period_results`. Any change to the frozen candidate, cost model,
statistical rules, splits, or gates invalidates this harness freeze and requires
a new versioned experiment.
