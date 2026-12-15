# Stage 3AM — Requirement / Spec / Code / Test Traceability

**Status:** FROZEN  
**Date:** 2026-12-15  
**Scope:** Trace each Stage 3AM requirement and frozen 3AJ/3AL rule to implementation and evidence.  
**Final authorization scope:** development and validation only.

## 1. Frozen artifact hashes

| Artifact | SHA-256 |
|---|---|
| Dataset | `35455c60128b536cfb44bdad0228655659aee0a916deda4f0a3eb30ccc24d0aa` |
| Dataset fingerprint | `eceb7971a62d7101` |
| 3AJ v1.0.0 preregistration JSON | `258a569d88411b5931931d046172cd548862b4887fc91cb3f2222fbef8c4c6cc` |
| 3AJ v1.0.1 amendment JSON | `0d345f1c6f57fda96f0270f81461565b0d8705f2751987fa7e2f4eddc056fced` |
| Frozen Stage 3AL candidate module | `b9d67969aeaf845d4d474a48cdf2702367e1f7bd229e21edd700a38e307109e6` |
| Stage 3AM harness module | `237a329718837c275ddc307db4c37c13131f097cb9dd604d6eecde66d98f1276` |
| Stage 3AM synthetic test module | `69fa0f32de90a18d08f0422da876f3c56354984591c14ed160ad9438c2a849b7` |
| Stage 3AM machine config | `db1fab74f8db0fa2ebc626bd61a4ee50771ab57f5e875535cf4eef61402b410c` |

Frozen Stage 3AL implementation commits: `6df5c79`, `8e78904`.  
The final Stage 3AM artifact commit is recorded in
`docs/STAGE3AM_FREEZE_RECORD.md` after the commit is created.

## 2. Requirement traceability

| Requirement / spec rule | Harness implementation | Evidence |
|---|---|---|
| DEMO only; LIVE disabled; no futures/leverage/shorting | No production service/API is touched; config records false for leverage/futures/shorting and production registration | `test_frozen_candidate_is_not_registered_in_production`, machine config |
| Do not modify existing strategies or DEMO state | New files only under `stage3al/`, tests, and docs | Git diff and clean Stage 3AL module hash |
| No production registration | Harness imports the isolated module; no registry mutation | `test_frozen_candidate_is_not_registered_in_production` |
| No ML/AI/GA/search/optimization | Harness has no search loop; config records `parameter_search_or_optimization: false` | Code review, machine config |
| No historical performance evaluation in 3AM | Historical evaluation is never invoked; all `evaluate_candles()` calls use synthetic candles | `test_zero_trade_synthetic_run_is_inconclusive` and remaining synthetic suite |
| Dataset pinned | `assert_pinned_dataset()` enforces exact path/hash/fingerprint | `test_historical_loader_requires_the_pinned_dataset`, `test_dataset_hash_and_fingerprint_contract` |
| Split boundaries | `SPLITS` with exact UTC bounds and exclusive ends | `test_split_boundaries_are_explicit_and_non_overlapping`, `test_exact_dev_validation_slices_load_without_test_period` |
| Quarantine forbidden | `FORBIDDEN_PERIODS` and pre-load rejection | `test_period_guard_rejects_test_and_quarantine_before_loading` |
| Untouched test forbidden | Label guard, date guard, range guard, and no authorization flag | `test_evaluate_candles_rejects_forbidden_labels_and_dates`, `test_period_guard_rejects_test_and_quarantine_before_loading` |
| Closed bars only | Frozen loader rejects incomplete bars; harness consumes its output | `test_dataset_hash_and_fingerprint_contract`, Stage 3AL frozen tests |
| Channels exclude signal bar | Frozen helpers unchanged; audited synthetically | `test_channels_exclude_current_bar` |
| ATR20 from completed bars | Frozen helper unchanged; audited synthetically | `test_atr20_is_simple_mean_and_ignores_future_bars` |
| No lookahead | Future-bar mutation test and strict signal timing review | `test_mutating_future_bars_does_not_change_past_entry_decision` |
| Next-open entry | Frozen candidate execution audited | `test_entry_fills_at_next_open_not_signal_close` |
| Fixed ATR stop | Frozen candidate execution audited | `test_stop_is_fixed_at_entry_fill_minus_signal_atr_distance` |
| Gap-through stop at open | Frozen candidate execution audited | `test_gap_through_stop_fills_at_open` |
| Stop precedence | Frozen candidate execution audited | `test_intrabar_stop_precedes_pending_channel_exit` |
| No same-bar re-entry | Frozen candidate execution audited | `test_entry_bar_stop_and_no_same_bar_reentry` |
| End-of-data liquidation | Frozen candidate execution audited | `test_end_of_data_liquidation` |
| Fee-aware sizing, exposure cap, min-notional | Frozen candidate execution audited | `test_exposure_cap_binds_and_effective_risk_is_below_target`, `test_insufficient_cash_and_min_notional_reject_small_orders` |
| Cost scenarios 34/50/96 bp | `COST_SCENARIOS`, `costs_from_scenario()`, config validation | `test_cost_scenarios_preserve_34_50_96_bp_round_trip`, `test_harness_config_rejects_relaxed_limits` |
| Before-cost gross and total cost | `trade_cost_decomposition()` reconstructs from raw prices and fills | `test_trade_statistics_reconstruct_before_cost_gross` |
| Cash and B&H benchmarks | `benchmark_cash()`, `benchmark_buy_and_hold()` | `test_benchmark_accounting_reconciles_before_costs`, `test_risk_matched_benchmark_uses_candidate_utilization` |
| Portfolio block bootstrap | Daily curve, 28-day primary, 14/56 sensitivity, seed `20240101` | `test_evaluate_candles_output_is_deterministic_and_complete`, `test_bootstrap_methods_are_deterministic_and_ci_brackets_mean` |
| Quarterly clustered trade bootstrap | `cluster_bootstrap_ci()`, `_trade_cluster()` | `test_machine_config_matches_frozen_harness_contract`, bootstrap tests |
| Profit concentration and top-3 | `trade_statistics()` | `test_profit_concentration_reports_top3_and_ex_top3` |
| Four-fold stability | `fold_statistics()` | `test_fold_stability_counts_positive_folds_and_concentration` |
| G2 dev+val count | `combine_authorized_period_results()` | `test_combining_dev_val_outputs_supplies_g2_sample_count` |
| G1–G14 decision semantics | `decision_from_metrics()` and `gate_metrics` | `test_decision_rejects_missing_small_sample_and_weak_evidence` |
| Missing metrics explicit | `null` in statistics/gate; INCONCLUSIVE decision | `test_zero_trade_synthetic_run_is_inconclusive` |
| Deterministic structured output | Versioned output dictionary with provenance and config | `test_evaluate_candles_output_is_deterministic_and_complete` |
| Source/config provenance | `source_hashes()`, `reproducibility_manifest()` | `test_reproducibility_manifest_has_required_provenance` |
| One worker / RAM ceiling | `HarnessConfig.validate()` | `test_harness_config_rejects_relaxed_limits`, machine config |
| No Docker build | No Docker invocation or simulation in Stage 3AM | Shell/command audit, docs |

## 3. Gate traceability

| Gate | Implementation location | Test/document |
|---|---|---|
| G1 data/no-lookahead | loader guards, `assert_candles_authorized()`, synthetic future mutation | `STAGE3AM_HARNESS_AUDIT.md` §4 |
| G2 sample size | `decision_from_metrics()`, `combine_authorized_period_results()` | `test_decision_rejects_missing_small_sample_and_weak_evidence` |
| G3 gross point estimate | `trade_statistics()` before-cost reconstruction | `test_trade_statistics_reconstruct_before_cost_gross` |
| G4 gross lower CI | quarterly cluster bootstrap | `test_decision_rejects_missing_small_sample_and_weak_evidence` |
| G5 net expectancy | quarterly clustered R bootstrap | `test_decision_rejects_missing_small_sample_and_weak_evidence` |
| G6 net returns | three cost scenarios | `test_high_cost_losing_trade_keeps_accounting_consistent` |
| G7 drawdown | `max_drawdown()` on marked-to-market curve | `test_drawdown_includes_initial_equity_and_liquidation_state` |
| G8 risk limits | `_risk_limits_ok()` plus frozen sizing fields | `test_exposure_cap_binds_and_effective_risk_is_below_target` |
| G9 benchmarks | B&H utilities and gate comparison | `test_benchmark_accounting_reconciles_before_costs` |
| G10 dependence robustness | block/cluster sign and significance comparison | `test_decision_rejects_missing_small_sample_and_weak_evidence` |
| G11 concentration | max and top-3 gross-win shares | `test_profit_concentration_reports_top3_and_ex_top3` |
| G12 stability | `fold_statistics()` | `test_fold_stability_counts_positive_folds_and_concentration` |
| G13 cost monotonicity | `cost_monotonic` gate field | `test_high_cost_losing_trade_keeps_accounting_consistent` |
| G14 independent audit | this stage's audit documents and reproduced identities | `docs/STAGE3AM_INDEPENDENT_AUDIT.md` |

## 4. Validation summary

- Ruff: clean for harness and test files.
- Pytest: 42 Stage 3AM tests passed; 65 tests passed with frozen 3AJ/3AL suites.
- Hash-seed stability: Stage 3AM suite passed under `PYTHONHASHSEED=1` and `999`.
- Real historical performance evaluations: zero.

## 5. Final decision

**READY FOR DEVELOPMENT/VALIDATION EVALUATION ONLY.**

Quarantine and untouched-test evaluation remain unauthorized. No LIVE, DEMO,
futures, leverage, shorting, parameter search, or promotion is authorized.
