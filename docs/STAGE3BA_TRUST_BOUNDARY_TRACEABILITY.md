# Stage 3BA Trust Boundary Traceability

This traceability matrix maps each Stage 3AZ residual finding (F1–F4) to the
Stage 3BA implementation, validation entry point, failure mode, and regression
tests. All paths are relative to the repository root. Stage 3BA changes only
the Stage 3AS trust-boundary/harness/metrics implementation and tests/docs; no
frozen specification, candidate, dataset, or evaluation output was changed.

## Boundary flow

1. **Source artifact input** to `validate_source_artifact`
   (`backend/app/services/backtest/stage3as/integrity.py`).
2. **Whole-artifact exact-JSON and finiteness pre-scan** (`_assert_finite_json`).
3. **Provenance/config/period identity** (`_validate_artifact_provenance`,
   `extract_period_metadata`, `validate_period_window`,
   `validate_artifact_config` against frozen config hash).
4. **Canonical trade/event parsing and lifecycle reconciliation**
   (`canonicalize_trades`, `canonicalize_events`, `reconcile_trades_and_events`).
5. **Scenario evidence v2** (`_validate_scenario_evidence`,
   `_validate_candle_closes`, `_validate_curve_ledger`,
   `_validate_scenario_result`): exact close evidence/digest, all three cost
   scenarios, ledger/curve replay, mark-to-market binding to candle closes,
   event signal-close binding, economic identities.
6. **Derived report validation**: scenario summaries, cost sensitivity, trade
   report, portfolio bootstraps, folds, exposure, daily curve, max drawdown,
   risk limits, ledger audit, benchmarks, gap-stop report, regime analysis.
7. **Mandatory authoritative-candle binding**
   (`_validate_authoritative_candles`, `_validate_benchmarks`,
   `_validate_regime_against_candles`): externally supplied candles are
   required at every validation/combination entry point and must satisfy the
   exact `CandleData` schema, symbol/timeframe/closed/timestamp/OHLC/volume
   rules, every embedded close, first open/last close benchmark reference, and
   regime context derivation.
8. **Validated detached representation** (`ValidatedSourceArtifact`): exact
   canonical values, deep-copied regime report, frozen dataclass.
9. **Combination** (`combine_period_results`): requires authoritative
   development and validation candles, validates both period artifacts against
   those candles, recomputes gates/statistics from validated values, copies
   period context reports, and publishes combined output. Unverified marks are
   never imported. `run_authorized_development_and_validation` loads each
   period's candles once, evaluates, and passes those exact candles into
   combination.

## Finding-to-control traceability

| Finding | Stage 3BA controls | Primary code | Direct regression tests |
| --- | --- | --- | --- |
| **F1 non-finite floats** | Whole artifact finite/exact-JSON scan; finite checks in every numeric helper; recomputation of every report field; non-finite values rejected before publication | `integrity.py`: `_assert_finite_json`, `_close_float`, `_require_float_or_none`, `_validate_scenario_summaries`, `_validate_trade_report`, `_validate_benchmarks`, `_validate_regime_analysis`, `validate_source_artifact` | `test_stage3ba_f1_nonfinite_report_floats_rejected_everywhere`, `test_stage3ba_f1_and_f4_exact_json_types_enforced`, promoted Stage 3AZ `test_r2_nan_in_source_report_fields_must_be_rejected*` |
| **F2 unbound marks / market provenance** | Scenario evidence `stage3ba-scenario-evidence-v2` with canonical `candle_closes` + `market_data_sha256`; open-bar `position_value == q(quantity * close)`; event signal close binding; benchmark reference binding; mandatory authoritative candles at both validation and combination entry points; exact `CandleData` schema/OHLC/volume/identity validation; self-consistent forged closes/digest rejected by external candles; authorized harness threads loaded candles; regime recomputation under authoritative candles | `harness.py`: `evaluate_candles`, `combine_period_results`, `_load_authorized_period_candles`, `run_authorized_evaluation`, `run_authorized_development_and_validation`; `integrity.py`: `market_data_closes_digest`, `_validate_candle_closes`, `_validate_curve_ledger`, `_validate_authoritative_candles`, `_authoritative_candle_price`, `_validate_benchmarks`, `_validate_regime_against_candles`, `validate_source_artifact` | `test_stage3ba_scenario_evidence_v2_fixture_shape`, `test_stage3ba_digest_uses_canonical_domain_prefix`, `test_stage3ba_f2_curve_open_marks_bound_to_candle_closes`, `test_stage3ba_f2_event_signal_close_bound_to_candle_closes`, `test_stage3ba_f2_candle_evidence_integrity_rejections`, `test_stage3ba_f2_authoritative_candles_bound_to_evidence`, `test_stage3ba_f2_combine_binds_supplied_authoritative_candles`, `test_stage3ba_f2_authorized_two_period_entrypoint_threads_candles`, `test_stage3ba_f2_mandatory_authoritative_candles_enforced`, `test_stage3ba_f2_self_consistent_embedded_closes_rejected_by_external_candles`, `test_stage3ba_f2_self_consistent_mark_forgery_rejected_by_external_candles`, `test_stage3ba_f2_authoritative_candle_schema_and_identity_rejections`, `test_stage3ba_f2_quantity_cash_equity_and_mark_mutations_rejected`, `test_stage3ba_f2_combined_period_tampering_and_wrong_period_candles_rejected`, promoted Stage 3AZ F2 tests |
| **F3 unvalidated regime context** | Exact regime schema; restricted trend/volatility/combined group vocabulary; per-row derived metric equality; half-year grouping derived from trades; aggregation to totals with only documented 6-decimal planned-risk row-rounding tolerance; deep-copy detachment; mandatory authoritative candle recomputation of note/definitions and all sections | `integrity.py`: `_validate_regime_context_section`, `_validate_regime_analysis`, `_validate_regime_against_candles`; `metrics.py`: `regime_analysis`, `_trade_summary_row` | `test_stage3ba_f3_regime_context_forgery_rejected`, `test_stage3ba_f3_regime_validation_subclass_and_alias_rejected`, `test_stage3ba_f3_validated_regime_is_detached_from_input`, `test_stage3ba_f3_regime_note_definition_wrong_period_and_metric_forgery_rejected`, promoted Stage 3AZ F3 tests |
| **F4 strict schemas / immutability** | Exact top-level and nested key sets; exact built-in JSON types; exact `str` decision/subclass rejection; extra/missing keys rejected; conflicting duplicate records rejected; derived folds/daily curve/portfolio/trade reports recomputed; post-validation input mutation isolated; copy detachment; frozen validated dataclass | `integrity.py`: `_validate_artifact_provenance`, `_validate_trade_report`, `_validate_folds_section`, `_validate_daily_curve`, `_validate_portfolio_section`, `_validate_cost_sensitivity`, `_validate_ledger_audit`, `ValidatedSourceArtifact`; `metrics.py` summary-row schema alignment | `test_stage3ba_f4_exact_nested_schemas_enforced`, `test_stage3ba_f4_decision_str_subclass_rejected`, `test_stage3ba_f4_validated_artifact_is_frozen`, `test_stage3ba_f4_source_artifact_decision_only_inconclusive`, `test_stage3ba_f4_conflicting_duplicates_and_subclasses_rejected`, `test_stage3ba_f4_post_validation_source_mark_mutation_is_isolated`, promoted Stage 3AZ schema/aliasing tests |

## Trust assumptions and boundary closure

- Authoritative candles are mandatory at `validate_source_artifact` and
  `combine_period_results`; there is no artifact-only or optional-candle path.
  Missing, non-sequence, wrong-length, or malformed candles are rejected before
  artifact results can be accepted or imported into combined processing.
- The authorized evaluation/combination entry points receive candles from the
  authorized loader (`load_authorized_candles`) and pass them into validation;
  artifacts cannot rewrite closes, timestamps, marks, benchmark references, or
  regime labels against those mandatory external candles. Mark validity and G7
  are never established merely from artifact self-consistency or an embedded
  digest.
- The documented F3 aggregate planned-risk tolerance
  (`0.000001 * number_of_groups`) accommodates only 6-decimal row-sum rounding
  of higher-precision per-trade planned risk; every per-row comparison remains exact
  and all other totals remain exact.
- No Python in-process monkeypatching after validation is in the threat model.
- No historical OHLCV rows, development/validation evaluation, quarantine, or
  untouched-test data were accessed in Stage 3BA.
