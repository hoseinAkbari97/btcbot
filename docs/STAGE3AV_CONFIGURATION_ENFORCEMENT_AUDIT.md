# Stage 3AV Configuration Enforcement Audit (Finding A)

## Decision for this finding

**PARTIALLY RESOLVED — TWO SPECIFIC RESIDUAL ISSUES REMAIN (A1, A2)**

The Stage 3AU correction enforces the exact frozen configuration through all
normal public entry points and lower-level helpers, but an adversary able to
construct a custom `EvaluationConfig` object or supply a serialized summary
artifact can still bypass parts of the identity check.

## Original Stage 3AT exploit

Stage 3AT showed that `EvaluationConfig.validate()` checked only that
`initial_equity` was positive/finite and that `default_cost_scenario` was one of
the three known names. As a result:

```python
replace(FROZEN_CONFIG, default_cost_scenario="optimistic").validate()
replace(FROZEN_CONFIG, initial_equity=Decimal("1000000")).validate()
evaluate_candles(candles, period_label="synthetic", config=modified)
```

validated and executed, allowing the primary assessment to use a different cost
scenario or initial capital than the Stage 3AP preregistration.

## Stage 3AU correction audited

`backend/app/services/backtest/stage3as/config.py` now defines explicit literal
frozen fields (`_FROZEN_CONFIG_FIELDS`), builds canonical JSON and hash from
those literals plus frozen costs/splits/period sets and the preregistration
hash, raises `FrozenConfigurationError(ValueError)` on mismatch, and validates
at public entry points and configuration-aware helpers before data access.
`harness.py` invokes validation before loading/using artifacts.

## Independent reproduction attempts

1. **Canonical identity reconstruction.** Independently rebuilt the expected
   canonical dictionary, JSON string, and SHA-256 from literal frozen values.
   Result: exact match to
   `7da3ab21ddb0454fd601d7af19b987db640fc0746cf33c8e38f7ac732b465510`.
2. **Field mutation sweep.** For each of 24 frozen fields, tested 28 mutation
   variants (including altered initial equity, optimistic/conservative/unknown
   default scenario, changed bootstrap settings, floors, thresholds, folds,
   workers, RAM limits, and historical/test flags). Every variant raised
   `FrozenConfigurationError` at `validate()` and at the tested public and
   lower-level entry points:
   `evaluate_candles`, `run_authorized_evaluation`,
   `run_authorized_development_and_validation`, `combine_period_results`,
   `reproducibility_manifest`, `load_authorized_candles`, `build_gate_table`,
   `trade_statistics`, `portfolio_bootstraps`, `fold_statistics`,
   `risk_limits_ok`.
3. **Nested mutable objects.** Mutated shared `FROZEN_COST_SCENARIOS`, `SPLITS`,
   and `AUTHORIZED_PERIODS`; `FROZEN_CONFIG.validate()` rejected each mutation,
   and validation returned to success after restoration.
4. **Validation-before-access ordering.** Replaced path resolution, file
   hashing, row iteration, loader, candle validation, and candidate-contract
   verification with failure traps; modified configurations were rejected
   before any trap ran.
5. **Primary/reporting scenarios.** Confirmed primary `base` scenario,
   1000 USDT initial equity, all three reporting cost scenarios, and rejection
   of unknown/non-primary scenario names on `evaluate_candles`.
6. **Forged configuration object (residual A1).** Created an
   `EvaluationConfig` subclass overriding `validate`, `canonical_dict`,
   `canonical_json`, and `config_hash` to report the frozen identity while
   setting `initial_equity=1000000` and sample floors to 1. `evaluate_candles`
   accepted it, executed with the altered equity, and reported the copied frozen
   hash `7da3ab...5510`.
7. **Altered serialized artifact config (residual A2).** Built a synthetic
   40/20 development/validation artifact pair, changed the development
   artifact's embedded `config.initial_equity` to `1000000.000000` and
   `config.workers` to `99` while leaving `config_hash` copied, and called
   `combine_period_results`. It returned successfully with G2 PASS and
   published the frozen hash, ignoring the altered embedded configuration
   fields.

## Regression tests

Passing direct assertions in `backend/tests/test_stage3av_independent_audit.py`:

- `test_finding_a_frozen_configuration_canonical_identity_independent`
- `test_finding_a_every_frozen_field_mutation_is_rejected` (28 cases)
- `test_finding_a_nested_shared_objects_cannot_be_mutated`
- `test_finding_a_validation_precedes_any_data_or_loader_access`
- `test_finding_a_primary_and_reporting_cost_scenarios_are_preserved`

Strict xfail regressions documenting residuals:

- `test_residual_finding_a_forged_configuration_object_with_copied_hash`
- `test_residual_finding_a_serialized_artifact_config_mutation_rejected`

Existing Stage 3AU and promoted Stage 3AT tests also pass.

## Audit result and remaining risk

- Normal callers using `FROZEN_CONFIG` or `replace(FROZEN_CONFIG, ...)` cannot
  bypass frozen configuration: **verified**.
- Residual A1 risk: because identity methods are looked up dynamically on the
  supplied instance, a forged subclass can claim the frozen hash while
  executing with altered capital or relaxed sample floors. A fix must compare
  authoritative attributes/identity rather than trusting overridable methods
  (or require exact built-in config identity).
- Residual A2 risk: `combine_period_results` does not verify the embedded
  `config` object in source artifacts against frozen canonical values. A
  tampered artifact can retain the copied hash while changing reported config
  fields; combined output can still reach G2 PASS for 40/20 artifacts.
- Until A1/A2 are fixed and re-audited, configuration integrity is not fully
  enforceable against hostile artifacts or forged Python objects.
