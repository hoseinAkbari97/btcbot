# Stage 3BB — Strict Schema and Immutability Audit

## Verdict

**STAGE3AZ-F4 is PARTIALLY RESOLVED: exact schema and immutability protections
work for evidence-bearing sections, but `gates`, `gate_metrics`, and
`decision_reason` are accepted without schema/derivation revalidation**
(low severity, finding 3BB-3).

## Audited implementation

- `backend/app/services/backtest/stage3as/integrity.py:2947`
  `_REQUIRED_ARTIFACT_KEYS` (exact top-level key set enforced at line 2987).
- `backend/app/services/backtest/stage3as/integrity.py:2978`
  `_validate_artifact_provenance`: exact JSON types via `_assert_finite_json`
  and exact `str` version/hash fields.
- `backend/app/services/backtest/stage3as/integrity.py:3108`
  `validate_source_artifact`: validates trades/events/curve/gap/regime/
  statistics/benchmarks with exact schemas, derives `decision == "INCONCLUSIVE"`,
  returns frozen `ValidatedSourceArtifact` with detached evidence.

## Independent attacks and results

| Attack | Test | Result |
| --- | --- | --- |
| Extra top-level and nested keys; missing keys across candidate/statistics/trade/exposure/folds/portfolio/cost_sensitivity/benchmarks/ledger/scenario/period/regime/gap | `test_stage3bb_f4_extra_and_missing_schema_keys_rejected` | rejected |
| `str` subclass decision/period label; `PASS`/`FAIL` source decision | `test_stage3bb_f4_string_subclasses_and_decision_values_rejected` | rejected |
| Duplicate trade id; duplicate execution with same payload; duplicate execution with conflicting payload | `test_stage3bb_f4_duplicate_conflicting_trade_identities_rejected` | rejected |
| Forged `dict` subclass artifact | `test_stage3bb_f4_object_subclasses_and_frozen_validated_result_rejected` | rejected |
| Mutating returned `ValidatedSourceArtifact` | same | raises `FrozenInstanceError` |
| Mutation between validation and combination (artifact and candles) | `test_stage3bb_f4_mutation_between_validation_and_combine_rejected` | rejected |
| Canonical decimal spellings (`+0001.500000`, `-0.000`, `1E+3`), non-canonical embedded close, strict JSON roundtrip | `test_stage3bb_f4_canonical_decimal_and_serialization_edges` | canonical accepted/rejected as expected; roundtrip positive control passes |
| Detached validated regime and trades | `test_stage3bb_f2_post_validation_mutation_isolated`, `test_stage3bb_f3_regime_detached_and_combined_half_year_rederived` | isolated |

## Residual finding 3BB-3 — unvalidated report claim fields

Source locations:

- `backend/app/services/backtest/stage3as/integrity.py:2947-2972`: keys
  `gates`, `gate_metrics`, `decision_reason` are required by the top-level key
  set.
- `backend/app/services/backtest/stage3as/integrity.py:3013`: only
  `type(decision_reason) is str` is checked. No check of `gates` type/content
  or `gate_metrics` schema/derivation.
- `validate_source_artifact` never revalidates these fields and ignores them
  when constructing the validated result.

Independent reproduction:

- `test_stage3bb_f4_gate_report_fields_currently_not_revalidated` sets
  `gates = None`, `gate_metrics = {"forged": True}`, and
  `decision_reason = "forged report claim"`; validation **accepts** the
  artifact and returns derived `decision == "INCONCLUSIVE"`.
- `test_stage3bb_f4_expected_gate_metrics_schema_enforced` asserts rejection
  and **fails**.

Impact: the forged claims do not influence derived gates or the combined
decision (combined recomputes gates from derived metrics), so this is not a
gate-bypass vulnerability. It is nevertheless an incomplete strict-schema
boundary: invalid report claim objects are accepted inside an artifact that
claims exact schema validation, and the raw artifact may later be consumed by a
consumer that reads `gates`/`gate_metrics`. Severity: low.

## Required correction

Either validate `gates`, `gate_metrics`, and `decision_reason` against the
recomputed gate table derived from validated evidence, or reject/remove these
report-only fields from accepted artifacts.
