# Stage 3AX Configuration Integrity Audit

## Scope and result

This audit independently verified the frozen Stage 3AP/Stage 3AS evaluation
configuration, exact-type enforcement, nested shared-global detection,
serialized artifact configuration validation, cost-table integrity, and
validation ordering. The original Stage 3AV A1/A2 exploits are blocked. One
remaining minor provenance defect (`STAGE3AX-R1`) is recorded below.

## Frozen identity verified

- Frozen configuration hash:
  `7da3ab21ddb0454fd601d7af19b987db640fc0746cf33c8e38f7ac732b465510`
  (unchanged from Stage 3AS, 3AT, 3AU, 3AV, and 3AW).
- Stage 3AP preregistration SHA-256:
  `a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484`
  (unchanged).
- Stage 3AQ candidate SHA-256:
  `6f3635715b4f65362b3019dcd0d22b3d237c121fb8777825eac714b08b40c8a6`
  (unchanged).
- Initial equity `1000` USDT; primary statistical scenario `base`;
  round-trip cost scenarios optimistic `34` bp, base `50` bp, conservative
  `96` bp.
- Sample admissibility floors `40` total / `15` validation; PASS floors `60`
  total / `20` validation / `8` entry quarters.
- Splits: development `[2021-01-01T00:00:00+00:00,
  2023-01-01T00:00:00+00:00)`, validation
  `[2023-01-01T00:00:00+00:00, 2024-01-01T00:00:00+00:00)`, quarantine
  `[2024-01-01T00:00:00+00:00, 2024-07-01T00:00:00+00:00)`, untouched test
  `[2024-07-01T00:00:00+00:00, 2026-09-01T00:00:00+00:00)`.
- Authorized periods: `{development, validation}`; forbidden periods:
  `{quarantine, test_untouched}`.
- Frozen assumptions, thresholds, strategy logic, costs, floors, splits,
  gates, and benchmark definitions were not changed by Stage 3AX.

## A1 — forged configuration subclass

- **Original exploit:** an `EvaluationConfig` subclass overriding
  `validate`/`canonical_dict`/`canonical_json`/`config_hash` was accepted with
  altered economic fields and reported the copied frozen hash.
- **Independent reproduction:** a fresh `Forged(EvaluationConfig)` subclass
  overrode those methods and a property, recorded calls, altered
  `initial_equity=1000000`, relaxed sample floors, set `workers=4` and
  `historical_evaluation_enabled=True`, and was passed to every public and
  lower-level configuration-taking API plus synthetic evaluation.
- **Stage 3AW correction:** `_require_exact_config_type` uses
  `type(config) is EvaluationConfig`; module-level validation reads exact
  dataclass fields via `asdict`, compares all fields against explicit frozen
  literals, and reconstructs canonical identity from module-level constants.
- **Independent verification:** all 17 attempted APIs raised
  `FrozenConfigurationError`; no overridden property/method was invoked.
  Mutation coverage exercised all 24 frozen fields plus wrong-type/edge cases,
  including block sensitivity tuple-to-list, below-ceiling RAM values, and
  altered floors/costs/splits/flags. All were rejected. Mutating a shared
  nested global (`FROZEN_COST_SCENARIOS`) caused validation failure and was
  detected by evaluation entry points as well.
- **Regression test result:** passed
  (`test_a1_forged_subclasses_properties_and_side_effects_never_invoked`,
  `test_a1_modified_exact_config_fields_rejected`,
  `test_a1_nested_global_mutation_is_detected`,
  `test_a1_serialization_roundtrip_tampering_rejected`).
- **Residual risk:** arbitrary runtime monkeypatching remains outside the
  in-process Python threat model.

## A2 — serialized embedded artifact configuration

- **Original exploit:** `combine_period_results` trusted copied top-level
  `config_hash` and ignored modified embedded source-artifact config fields.
- **Independent reproduction:** fresh synthetic source artifacts had embedded
  config fields altered while keeping the copied frozen hash, including initial
  equity, workers, sample floors, historical/test flags, nested cost
  round-trip bp, split authorization/end timestamp, authorized-period list,
  preregistration hash, missing/extra fields, and top-level hash. Mutations
  targeted development and validation artifacts separately.
- **Stage 3AW correction:** `artifact_config_dict` emits the complete
  configuration; `validate_artifact_config` requires exact field set, validates
  every scalar/nested decimal type and value, exact cost table, exact frozen
  splits and authorization booleans, exact period sets, and independent frozen
  canonical JSON/hash reconstruction. `validate_source_artifact` validates this
  before parsing trades/events; `combine_period_results` validates both
  artifacts before deriving counts or gates.
- **Independent verification:** all 14 embedded-config mutation cases raised
  `ValueError` or `FrozenConfigurationError`; tampering development or
  validation alone was rejected; invalid embedded configuration took precedence
  over malformed trade fields; valid serialized round-trip was accepted.
- **Regression test result:** passed
  (`test_a2_embedded_config_tampering_rejected_even_with_copied_hash`,
  `test_a2_both_artifacts_validated_before_combination`,
  `test_trust_boundary_rejects_forged_config_before_artifact_trade_fields`).
- **Residual risk:** `STAGE3AX-R1` below.

## STAGE3AX-R1 — null declared artifact config hash accepted

- **Defect:** `_validate_artifact_provenance` passes
  `output_dict["config_hash"]` to `validate_artifact_config` without requiring
  a string type; `validate_artifact_config` treats
  `declared_config_hash=None` as “no declared hash” and only validates embedded
  fields.
- **Independent reproduction:**
  `test_a2_null_declared_config_hash_must_be_rejected` sets a valid source
  artifact's top-level `config_hash` to `null`; `validate_source_artifact`
  accepts it. The embedded configuration still matches the frozen identity, so
  this does not allow altered configuration values or sample/gate relaxation.
- **Stage 3AW correction:** partial; embedded config validation is complete,
  but top-level declared hash presence/string type is not enforced.
- **Independent verification:** strict xfail confirms acceptance; all other
  config integrity checks pass.
- **Regression test result:** 1 strict xfail (`STAGE3AX-R1`).
- **Residual risk:** low; provenance metadata contract is incomplete. Require a
  non-null exact string equal to the reconstructed frozen hash in the
  remediation stage.

## Static and test evidence

- Stage 3AX independent suite: 99 collected, 95 passed, 4 strict xfailed
  (config-integrity tests all passed except the one strict xfail for R1).
- Required suites combined: 445 passed, 4 strict xfailed under hash seeds
  0, 1, and 999, single worker.
- Ruff check, Ruff format check, and strict mypy on Stage 3AS passed.
- No historical rows were loaded or evaluated; synthetic fixtures only.
