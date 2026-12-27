# Stage 3AY R1 — Configuration Provenance Remediation

## Finding

**STAGE3AX-R1 (low):** artifact top-level `config_hash: null` was accepted
because `validate_artifact_config` treated `declared_config_hash=None` as an
absent declaration. The embedded configuration fields still validated against
the frozen identity, but the required explicit non-empty hash binding could be
omitted or nulled.

## Root cause

Provenance validation treated the declared hash as optional and validated only
the embedded fields. There was no mandatory exact-type check on the declared
hash and no explicit exact-serialization check for all embedded configuration
values.

## Required remediation and implementation

The artifact trust boundary now enforces an exact, mandatory configuration
identity:

1. **Declared hash requirement:** `_validate_artifact_provenance` requires
   `type(declared_hash) is str` and a non-empty value before embedded
   configuration validation. `validate_artifact_config` repeats the exact-type
   non-empty check and requires `declared_config_hash == observed_hash`.
2. **Independent reconstruction:** `validate_artifact_config` never trusts the
   declared hash. It validates every embedded field against explicit frozen
   literals and canonical JSON, reconstructs the canonical configuration, then
   computes `SHA-256` of the reconstructed canonical JSON. That result must
   equal both the frozen `FROZEN_CONFIG_HASH`
   (`7da3ab21ddb0454fd601d7af19b987db640fc0746cf33c8e38f7ac732b465510`)
   and the declared top-level `config_hash`.
3. **Exact embedded configuration:** the embedded object must have exactly the
   frozen field set. Integer, boolean, string, list, cost-table, and split
   fields require exact types and values. Decimal fields must be strings and
   must equal the exact frozen artifact serialization (`initial_equity`
   `"1000.000000"`, `confidence_level` `"0.95"`, `gross_edge_floor_bp`
   `"96"`, `gross_ci_floor_bp` `"50"`, `max_drawdown` `"0.40"`,
   `max_top1_gross_win_share` `"0.50"`, `max_fold_net_pnl_share` `"0.75"`).
4. **No alternate serialization bypass:** alternate decimal spellings such as
   `"1000"`, `"1000.0"`, `"01000.000000"`, cost values such as `"50.0"`,
   `"13.0"`, tuple-instead-of-list `block_sensitivity_days`, UTC `Z` instead of
   `+00:00` split timestamps, reordered `authorized_periods`, missing/extra
   fields, and unexpected cost-table keys are rejected.
5. **No subclass bypass:** configuration entry points validate exact
   `EvaluationConfig` type before invoking any instance override; `str`
   subclasses supplied as `config_hash` are rejected because exact type is
   required.

## Rejection matrix

The Stage 3AY suite rejects all of the following for `config_hash`:

- `null`, missing key, empty string, whitespace, all-zero hash, uppercase hash,
  overlong hash, boolean, integer, list, and a `str` subclass.

The suite rejects all of the following embedded configuration mutations on
either development or validation artifact:

- wrong numeric/boolean types, wrong frozen numeric values, noncanonical
  decimal strings, malformed/missing/extra fields, mutated cost table values
  or alternate serialization, unauthorized/mutated split values or alternate
  split timestamp serialization, appended/removed/reordered period lists,
  wrong preregistration hash, tuple `block_sensitivity_days`, and unexpected
  keys.

Positive controls confirm that the exact frozen artifact configuration survives
JSON round-trip, validates, returns canonical config with `initial_equity`
`Decimal("1000")`, and combines normally.

## Residual risk

The threat model remains the in-process and serialized artifact boundary.
Arbitrary Python interpreter monkeypatching after validation remains outside
scope. No residual R1 defect was identified within the trust boundary.
