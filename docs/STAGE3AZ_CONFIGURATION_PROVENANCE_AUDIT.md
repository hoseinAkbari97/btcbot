# Stage 3AZ Configuration Provenance Audit (R1 and Stage 3AV A1/A2)

## Decision for R1

**STAGE3AX-R1 is independently verified RESOLVED.** No configuration-provenance
bypass was found. Frozen values and identity reconstruction were not modified.

## Audited source locations

- `backend/app/services/backtest/stage3as/config.py:81-107` — pinned frozen
  cost scenarios (`optimistic`, `base`, `conservative`).
- `config.py:150-211` — frozen initial equity, exact field map, canonical
  serialization and `FROZEN_CONFIG_HASH`.
- `config.py:214-348` — exact-type config validation, frozen literal checks,
  canonical identity reconstruction, and `validate_config` module-level guards.
- `config.py:449-453` — import-time frozen config self-check.
- `backend/app/services/backtest/stage3as/integrity.py:733-928` —
  `_validate_embedded_cost_table`, `validate_artifact_config`,
  `validate_artifact_cost_table`.
- `integrity.py:2029-2101` — required artifact provenance fields and exact
  non-empty string `config_hash` check.
- `backend/app/services/backtest/stage3as/harness.py:220-413` —
  `evaluate_candles` emits exact frozen config and artifact configuration.
- `harness.py:480-494` — `combine_period_results` validates frozen config and
  validates both complete source artifacts before derivation.

## Original Stage 3AX before/after

- **Before (Stage 3AX):** `validate_artifact_config` treated a missing/null
  declared `config_hash` as optional; artifact top-level `config_hash: null`
  was accepted. The original strict-xfail reproduction is recorded in
  `docs/research/stage3ax/independent_audit.json`.
- **After (Stage 3AY):** `_validate_artifact_provenance`
  (`integrity.py:2080-2081`) requires `type(declared_hash) is str` and a
  non-empty value, and `validate_artifact_config` independently reconstructs
  the frozen canonical JSON/hash and rejects any mismatch. The independent
  Stage 3AZ test `test_stage3av_a2_config_hash_must_be_exact_nonempty_string`
  re-creates 11 malformed variants (`null`, empty, whitespace, zero hash,
  uppercase, trailing space, bool, int, list, missing key, `str` subclass) on
  both development and validation fixtures; all are rejected.

## Independent Stage 3AZ attacks and outcomes

All fixtures came from the fresh Stage 3AZ fixture module, not Stage 3AY
helpers. Each artifact mutation is tested on both development and validation
sides where applicable.

| Attack | Number of variants | Independent result |
| --- | --- | --- |
| Declared `config_hash` malformed/missing/wrong type | 11 | All rejected (`ValueError`/`FrozenConfigurationError`) |
| Embedded frozen config field exact identity mutations: equity spelling/leading zero, cost fee spelling, max-drawdown spelling, split timestamp spelling, block list tuple, authorized period reorder, forbidden list, unauthorized split, changed threshold, extra field, missing field, workers changed | 14 | All rejected |
| Top-level `cost_scenarios_bp_per_side` alternate spellings/extra/missing/values | 3+ | All rejected |
| All 24 frozen `EvaluationConfig` fields mutated via `dataclasses.replace` | 24 | All rejected by `validate_config` and `config_hash_for_config` |
| Forged `EvaluationConfig` subclass overriding `validate`, `canonical_dict`, `canonical_json`, `config_hash`, carrying altered equity/floors/workers/flags, passed to 17 public and lower-level APIs | 1 class × 17 APIs | All raise `FrozenConfigurationError`; override methods are never invoked (recorded call list empty) |

Exact source tests:

- `test_stage3av_a2_config_hash_must_be_exact_nonempty_string`
- `test_stage3av_a2_embedded_config_exact_identity_mutations_rejected`
- `test_stage3av_a2_top_level_cost_table_alternate_serialization_rejected`
- `test_stage3av_a1_forged_config_subclass_rejected_without_override_calls`
- `test_stage3av_a1_every_frozen_config_field_mutation_rejected`
- `test_r1_key_order_and_duplicate_identity_json_effective_value`
- `test_r1_combined_rejects_config_identity_tamper_on_either_side`

The key-order/duplicate test verifies canonical identity is invariant to mapping
insertion order and that duplicate JSON identity keys collapse to the last
effective value at parse time, which is then still validated exactly. A last
invalid duplicate cannot be hidden behind an earlier valid occurrence.

The independent fixture itself reconstructs artifacts with the frozen config
serialization; valid round-trip validation succeeds, so rejection is specific
to mutations rather than a fixture/schema mismatch.

## Original Stage 3AV A1/A2 re-challenge

- **A1 forged subclass:** a fresh subclass with a call-recording override
  behaves like the Stage 3AV exploit. Passing it to `validate_config`,
  canonical helpers, `artifact_config_dict`, `evaluate_candles`,
  `combine_period_results`, statistics/risk/fold/bootstrap helpers,
  `run_authorized_evaluation`, `run_authorized_development_and_validation`,
  `reproducibility_manifest`, and `build_gate_table` raises before any override
  is called. **Verified resolved.**
- **A2 embedded config tampering:** all 14 embedded mutations on fresh
  synthetic development/validation artifacts are rejected even when the
  top-level hash is unchanged; both sides are validated before combination.
  **Verified resolved.**

## Residual observations

- In-process Python monkeypatching of frozen module globals after import is
  outside the serialized-artifact threat model; no claim is made to prevent it.
- Top-level extra artifact keys are accepted by the provenance check because
  `_REQUIRED_ARTIFACT_KEYS` is checked as a subset; this is a schema strictness
  gap tracked as low-severity Stage 3AZ-F4 in the source-report audit. It does
  not allow altering frozen config identity.

## Verification references

Stage 3AZ suite and regression/static results are recorded in
`docs/STAGE3AZ_INDEPENDENT_REAUDIT.md` and
`docs/research/stage3az/independent_audit.json`. Frozen hashes remained:

- preregistration `a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484`
- evaluation config `7da3ab21ddb0454fd601d7af19b987db640fc0746cf33c8e38f7ac732b465510`
- candidate `6f3635715b4f65362b3019dcd0d22b3d237c121fb8777825eac714b08b40c8a6`
