# Stage 3AZ Trust-Boundary Bypass Audit

## Objective and baseline

This audit attempted to bypass the Stage 3AY trust boundary beyond the three
original Stage 3AX findings. No implementation code was modified. Baseline:

- branch `main`;
- Stage 3AY WIP `54b0fca7b76a2caf3cd0fd7f6fd2f064bfe77022`, final
  `8f636fbc92cd6351596d7325be1d3f939f2e8400`;
- Stage 3AY source hashes match `docs/research/stage3ay/remediation.json`;
- frozen preregistration SHA-256
  `a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484`,
  evaluation config hash
  `7da3ab21ddb0454fd601d7af19b987db640fc0746cf33c8e38f7ac732b465510`,
  candidate SHA-256
  `6f3635715b4f65362b3019dcd0d22b3d237c121fb8777825eac714b08b40c8a6`.

## Bypass attempt matrix

| Attack class | Independent probes (fresh Stage 3AZ fixtures) | Outcome |
| --- | --- | --- |
| Direct function calls / alternate APIs | `validate_config`, canonical helpers, `artifact_config_dict`, `evaluate_candles`, `combine_period_results`, `trade_statistics`, `risk_limits_ok`, `fold_statistics`, `portfolio_bootstraps`, `run_authorized_evaluation`, `run_authorized_development_and_validation`, `reproducibility_manifest`, `build_gate_table` with forged config; direct `validate_source_artifact` mutation probes | Forged config rejected by exact-type check before any override call (17 APIs). Direct source validation rejects all tampered evidence; source gates/gate_metrics never consumed. Residual: `validate_source_artifact` returns raw `regime_analysis` alias (F4). |
| Forged `EvaluationConfig` subclass / overridden identity | Subclass overriding `validate`, `canonical_dict`, `canonical_json`, `config_hash` with changed equity/floors/flags | Rejected everywhere (`FrozenConfigurationError`); override call log empty. |
| Config artifact provenance | Null/empty/missing/malformed/subclass hash (11 variants × both periods); 14 exact embedded config mutations; top-level cost-table alternate serialization; all 24 frozen fields mutated; key-order and duplicate JSON effective-value probes; combined side tamper | All rejected except exact frozen configuration with valid hash. Canonical reconstruction is independent of mapping key order; duplicate JSON keys collapse last-wins at parser and effective value is validated. |
| Duplicate/reordered events and trades | Semantically duplicate decimal/timestamp trade rows; conflicting same-identity rows; duplicate trade IDs; duplicate/reordered/extra/missing events; reused fills; `entry_skipped` contradictions; non-final end-of-data liquidation | All rejected by canonical Decimal/UTC identity, duplicate/conflict logic, and lifecycle reconciliation. |
| Missing/extra/contradictory fields | Extra top-level artifact keys; extra keys in `statistics.trade`/`cost_sensitivity`/`ledger_audit`; extra regime top-level keys; missing required fields; contradictory event/trade fields | Missing/consumed contradictions rejected. Schema strictness gaps: extra top-level/nested keys accepted (F4), extra regime keys republished (F3). |
| Labels, boundaries, fabricated counts | Swapped/fabricated labels, moved starts/ends, wrong bars, unauthorized flags, entry at forbidden boundary, forged sample counts, sample-floor boundary matrix (39/40, 14/15/19/20, 7/8 quarters) | Rejected / derived only from canonical trades; combined sample decision INCONCLUSIVE below floors, 40+20+8-quarter positive control reaches expected gates. |
| Caller-controlled overrides / optional args | `sample_size` removed from `evaluate_candles`, `combine_period_results`, `run_authorized_evaluation`; `TypeError` on injection; config passed explicitly | No override path; sample size derived from trades. |
| Non-finite numeric values | `NaN` strings in trade fields; binary floats in trade/report fields; bools in numeric fields; `Infinity` strings | Trade fields rejected; report `NaN` accepted by `_close_float` comparison bug (F1); `NaN` in regime context accepted (F1/F3). |
| Precision/rounding edge cases | 7-dp quantity, duplicate semantic decimals with different strings, exponent overflow `1e9999`, timestamp offset forms, exact cost-component reconciliation | Rejected or normalized exactly per frozen 6-dp/step rules; canonical decimal cap rejects extreme exponents. |
| Scenario identity inconsistency | Scenario key mismatch, wrong `cost_scenario`, wrong `initial_equity`, scenario copies mutated, base/optimistic/conservative cross-check | All rejected; all three scenarios independently revalidated; combined scenario returns recomputed. |
| Missing/fabricated benchmarks | Forged full return, negative reference price, alias mismatch, forged exposure fraction, extra/missing benchmark keys | Rejected; benchmark rows recomputed from frozen formulas; alias must equal risk-matched row. |
| Inconsistent timestamps/equity points | Curve timestamp shift, removed row, negative cash/position, false equity, flat/open contradictions, wrong final cash | Rejected by exact timestamp/bar count, ledger replay, and equity identities. Residual F2: internally consistent open marks not bound to candles can still be rewritten. |
| TOCTOU / mutation after validation | Mutate input artifact's `regime_analysis` after `validate_source_artifact`; mutate returned combined output; mutate source after combination | Validated artifact aliases source regime mapping (F4), so TOCTOU on that reference is observable; `combine_period_results` deep-copies returned output and revalidates within one call, so post-output/source mutation does not alter an already returned combined result. |
| Mutable/shared process state | In-process monkeypatching of frozen module globals after import | Outside serialized-artifact threat model; module-level validation re-checks canonical identity on each public call where tested. |

## Validation-before-consumption check

`validate_source_artifact` order (`integrity.py:2116-2268`) validates config,
artifact schema/period, canonical trades/events, lifecycle, all three scenario
economic/curve pipelines, candidate-scenario equality, report claims,
benchmarks, gap report, and regime report before returning a
`ValidatedSourceArtifact`. `combine_period_results` (`harness.py:480-695`)
validates both artifacts completely before scaling validation trades or
computing any pooled statistics/gates, and recomputes gate metrics from
validated/recomputed fields. `build_gate_table` consumes only recomputed
`GateMetrics` and frozen config. F2 shows that one validated input component
(open curve marks) remains unbound to market data, but validation itself
occurs before gate construction and downstream consumption.

## New findings summary

| ID | Severity | Bypass/effect | Evidence |
| --- | --- | --- | --- |
| STAGE3AZ-F1 | Medium | NaN bypasses `_close_float` tolerance; accepted in report fields, republished in regime context, may make strict JSON serialization fail | `test_r2_nan_in_source_report_fields_must_be_rejected` (strict xfail), `test_r2_regime_context_forgery_is_accepted_and_published` |
| STAGE3AZ-F2 | High | Rewritten open curve marks pass validation and flip max drawdown/G7/combined decision without changing trades/events/cash/final equity | `test_stage3az_f2_curve_mark_rewrite_flips_g7_and_combined_decision`, strict xfail `..._gate_decision_must_not_depend_on_unbound_curve_marks` |
| STAGE3AZ-F3 | Medium | Forged regime context `gross_expectancy_bp`, `net_expectancy_r`, `win_rate`, group names, extra keys accepted and republished | `test_r2_regime_context_forgery_is_accepted_and_published`, strict xfail `..._metrics_must_be_rejected_when_forged` |
| STAGE3AZ-F4 | Low | Extra top-level/nested keys and `str` subclass decision accepted; raw regime alias returned | `test_r2_extra_top_level_key_and_decision_str_subclass_accepted_schema_gap`, `test_toctou_aliasing_of_regime_analysis_and_output_isolation`, `test_r2_ignored_statistics_and_extra_nested_keys_do_not_influence_combined_output` |

## Conclusion

No bypass was found for the original R1/R2/R3 claim families or the five
Stage 3AV exploits. Four new residuals remain, including high-severity F2.
These must be remediated and independently re-audited before any evaluation
authorization.
