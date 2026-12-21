# Stage 3AW Configuration Integrity Remediation (Findings A1 and A2)

## Findings

- `STAGE3AV-A1`: a forged `EvaluationConfig` subclass overriding
  `validate`, `canonical_dict`, `canonical_json`, and `config_hash` was accepted
  by public entry points with altered `initial_equity` and relaxed floors while
  reporting the copied frozen hash.
- `STAGE3AV-A2`: `combine_period_results` ignored modified embedded artifact
  configuration fields (for example `config.initial_equity = "1000000.000000"`
  and `config.workers = 99`) when the top-level `config_hash` still held the
  frozen value.

## Original exploits

Stage 3AV constructed:

```python
class ForgedConfig(EvaluationConfig):
    def validate(self): return None
    def canonical_dict(self): return FROZEN_CONFIG.canonical_dict()
    def canonical_json(self): return FROZEN_CONFIG.canonical_json()
    def config_hash(self): return FROZEN_CONFIG_HASH

forged = ForgedConfig(initial_equity=Decimal("1000000"), sample_pass_min_total=1, ...)
evaluate_candles(candles, period_label="synthetic", config=forged)
```

and modified serialized artifacts:

```python
dev["config"]["initial_equity"] = "1000000.000000"
dev["config"]["workers"] = 99
combine_period_results(dev, val)  # accepted with copied dev["config_hash"]
```

Both returned results tagged with the frozen configuration hash.

## Root cause

- Public entry points and lower-level helpers called the overridable instance
  method `config.validate()`, so a subclass could suppress validation.
- The object identity API (`canonical_dict`, `config_hash`) was also dispatched
  through instance methods that a subclass could override.
- Artifacts embedded only a partial configuration representation, and
  `combine_period_results` trusted the top-level `config_hash` plus a few
  selected fields instead of reconstructing identity from all embedded fields.

## Trust-boundary correction

`backend/app/services/backtest/stage3as/config.py`:

- Added module-level `validate_config(config: EvaluationConfig | None)` that
  first requires exact type identity (`type(config) is EvaluationConfig`).
  Forged subclasses and proxies are rejected with `FrozenConfigurationError`
  before any attribute or overridden method is invoked.
- Validates every frozen field explicitly, including exact `Decimal` type and
  exact frozen values, integer/bool/string exact types, immutable sensitivity
  tuple, workers = 1, RAM ceilings, and disabled historical/test authorization.
- Builds the canonical dictionary from the explicit literal frozen field map
  via `dataclasses.asdict` on the exact instance and compares complete canonical
  JSON plus SHA-256 to the import-time frozen identity.
- Detects post-import mutation of nested shared globals
  (`FROZEN_COST_SCENARIOS`, `SPLITS`, `AUTHORIZED_PERIODS`,
  `FORBIDDEN_PERIODS`) because the observed canonical JSON includes those
  globals and is compared to the frozen snapshot.
- Added `artifact_config_dict()` emitting the complete frozen configuration with
  all fields, cost scenarios, split boundaries/authorization, period lists, and
  preregistration hash.  `evaluate_candles` now embeds this complete
  configuration.
- Module-level canonical helpers (`canonical_dict_for_config`,
  `canonical_json_for_config`, `config_hash_for_config`,
  `artifact_config_dict`) all validate first and never dispatch through
  overridable instance methods.

All public and lower-level call sites now call module-level `validate_config`
before work or data access: `evaluate_candles`, `combine_period_results`,
`run_authorized_evaluation`, `run_authorized_development_and_validation`,
`reproducibility_manifest`, `load_authorized_candles`,
`build_gate_table`, `trade_statistics`, `portfolio_bootstraps`,
`fold_statistics`, and `risk_limits_ok`.  `execution.py` and artifact output
deep-copy the frozen cost table so returned dicts cannot alias harness state.

`backend/app/services/backtest/stage3as/integrity.py`:

- Added `validate_artifact_config(raw_config, declared_config_hash)` which
  requires the exact complete field set, exact canonical values for every
  scalar, nested cost table, splits (including authorization booleans), period
  lists, and preregistration hash; reconstructs canonical identity from actual
  fields; compares canonical JSON/hash with the frozen identity; and only then
  checks the declared hash.
- Added `validate_artifact_cost_table` for the artifact-level cost table.
- `validate_source_artifact` applies frozen config validation before artifact
  schema/config provenance, then the rest of the unified pipeline.

The frozen config hash is unchanged:
`7da3ab21ddb0454fd601d7af19b987db640fc0746cf33c8e38f7ac732b465510`.

## Regression tests

Promoted from strict xfail to passing in
`backend/tests/test_stage3av_independent_audit.py`:

- `test_residual_finding_a_forged_configuration_object_with_copied_hash`
- `test_residual_finding_a_serialized_artifact_config_mutation_rejected`

Added in `backend/tests/test_stage3aw_trust_boundary.py`:

- `test_forged_config_subclass_overrides_are_never_invoked`
- `test_exact_config_with_noncanonical_nested_values_rejected`
- `test_artifact_embedded_config_tampering_rejected_despite_copied_hash`
  (parametrized over initial equity, workers, seed, sample floor, historical
  flag, nested cost scenario, split authorization, missing field, extra field,
  and artifact-level cost table mutation)
- `test_both_artifacts_are_fully_validated_before_deriving_results`
- `test_non_object_artifact_and_embedded_config_rejected`
- `test_artifact_provenance_mismatch_rejected`

## Independent verification evidence

- A forged subclass whose overridden methods record calls raised
  `FrozenConfigurationError` across `validate_config`, `evaluate_candles`,
  `combine_period_results`, `build_gate_table`, `trade_statistics`,
  `portfolio_bootstraps`, `fold_statistics`, and `risk_limits_ok`; the recorded
  call list was empty.
- Stage 3AV and Stage 3AW config-mutation matrices rejected every tampered
  artifact configuration even with `config_hash` equal to the frozen hash.
- Existing Stage 3AU/3AV tests for exact frozen identity, nested global
  mutation, and validation-before-loader/data access all pass.
- `ruff check`, `ruff format --check`, and strict `mypy` pass for the Stage 3AS
  package.

## Residual risk

Configuration is enforced in-process in Python.  Runtime monkeypatching with
arbitrary code execution privileges is outside this boundary.  Callers must
still obtain artifacts through the validated pipeline; direct use of internal
helper functions on unvalidated raw data is not a supported API.
