# Stage 3AU Configuration Integrity Remediation

## Scope

This document records resolution of Stage 3AT **Finding A**: frozen evaluation
configuration was not enforced by the Stage 3AS harness.

The Stage 3AP preregistration hash was verified unchanged:

`a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484`

No economic threshold, cost scenario value, sample-size floor, split boundary,
or strategy rule was changed.

## Original Stage 3AT exploit

Stage 3AT demonstrated that the following configurations validated and could be
passed to the public evaluation entry point:

```python
replace(FROZEN_CONFIG, default_cost_scenario="optimistic").validate()
replace(FROZEN_CONFIG, initial_equity=Decimal("1000000")).validate()
evaluate_candles(candles, period_label="synthetic", config=modified_config)
```

This allowed primary statistics to use a non-base cost scenario or a different
initial capital than the frozen preregistered assessment.

## Root cause

`EvaluationConfig.validate()` originally checked only:

- `initial_equity` was finite and positive (not exactly 1000 USDT);
- `default_cost_scenario` was one of the three known scenario names (not
  exactly `"base"`).

There was no canonical configuration identity tying the complete configuration
to the frozen Stage 3AP/3AS baseline. Lower-level public helpers that accept an
`EvaluationConfig` also did not re-validate it.

## Correction

`backend/app/services/backtest/stage3as/config.py` now:

1. Defines authoritative frozen values in an explicit literal field map
   `_FROZEN_CONFIG_FIELDS`, rather than deriving truth from mutable dataclass
   defaults.
2. Builds `FROZEN_CONFIG` from that explicit map and validates it at import.
3. Builds the frozen canonical dictionary from the explicit field map, frozen
   cost scenarios, frozen splits, authorized/forbidden period sets, and the
   Stage 3AP preregistration SHA-256.
4. Serializes the canonical JSON once and computes `FROZEN_CONFIG_HASH`.
5. Uses an explicit `FrozenConfigurationError(ValueError)` for every
   configuration rejection.
6. Enforces exact frozen values for `initial_equity` (1000 USDT), primary cost
   scenario (`"base"`), and every other frozen field.
7. Compares the complete observed canonical JSON and SHA-256 against the frozen
   identity, rejecting any difference rather than silently substituting
   defaults.
8. Preserves all three reporting scenarios: `optimistic`, `base`,
   `conservative`.

Validation is now enforced at every public evaluation path and accepted lower-
level entry point:

- `evaluate_candles`
- `combine_period_results`
- `run_authorized_evaluation`
- `run_authorized_development_and_validation`
- `reproducibility_manifest`
- `load_authorized_candles` (before any path or hash access to price rows)
- `build_gate_table`
- `trade_statistics`
- `portfolio_bootstraps`
- `fold_statistics`
- `risk_limits_ok`

`load_authorized_candles` now defaults to `FROZEN_CONFIG` rather than
constructing a fresh default instance.

## Frozen identity

- Configuration hash:
  `7da3ab21ddb0454fd601d7af19b987db640fc0746cf33c8e38f7ac732b465510`
- Frozen initial equity: `1000` USDT
- Frozen primary cost scenario: `base`
- Frozen sample floors: 60 combined trades, 20 validation trades, 8 entry
  quarters.

The hash is unchanged from the Stage 3AS freeze, confirming the corrected
identity still describes the same frozen economic configuration.

## Regression tests

Added in `backend/tests/test_stage3au_remediation.py`:

- `test_finding_a_modified_initial_equity_is_rejected`
- `test_finding_a_modified_default_cost_scenario_is_rejected`
- `test_finding_a_other_frozen_configuration_fields_are_rejected`
- `test_finding_a_nested_configuration_mutation_is_rejected`
- `test_finding_a_configuration_identity_hash_is_frozen_and_validated`
- `test_finding_a_invalid_configuration_rejected_before_row_or_loader_access`
- `test_finding_a_frozen_configuration_values_and_primary_scenario`
- `test_finding_a_lower_level_public_helpers_validate_config`

The Stage 3AT finding tests were also promoted from strict xfail expectations to
direct assertions of the remediated behavior in
`backend/tests/test_stage3at_independent_audit.py`.

## Verification result

All listed tests pass. Modified configurations and nested configuration
mutations are rejected with `FrozenConfigurationError` before any historical
row access. Valid frozen configuration continues to evaluate synthetic fixtures
with primary `base` scenario and 1000 USDT initial equity.
