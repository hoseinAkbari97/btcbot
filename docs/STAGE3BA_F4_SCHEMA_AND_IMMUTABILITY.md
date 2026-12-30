# Stage 3BA F4 — Strict Schemas and Immutability

## Finding

**STAGE3AZ-F4 (low):** the Stage 3AZ re-audit found four schema/aliasing gaps:
extra top-level artifact keys were accepted despite the exact-schema
traceability claim; `decision` membership was tested before exact `str` type so
a `str` subclass was accepted; extra keys in `statistics.trade`,
`cost_sensitivity`, and `ledger_audit` were ignored or accepted; and
`validate_source_artifact` returned the raw `regime_analysis` reference so
post-validation mutation aliased the validated artifact.

## Root cause

Several validators checked required keys without enforcing an exact key set or
exact built-in types. The validated result constructed directly from input
containers without defensively copying nested report structures.

## Remediation implemented

`integrity.py` now enforces strict exact schema, exact built-in JSON types, and
defensive validated representations throughout the source-artifact boundary:

1. **Exact top-level provenance schema:** `_validate_artifact_provenance`
   requires the exact required top-level key set, rejecting missing and
   unexpected keys with explicit field lists. Exact version/identity strings,
   exact non-empty `config_hash`, exact `decision` type and membership, exact
   candidate schema, and exact `statistics` schema are enforced.
2. **Exact nested schemas:** candidate, scenario evidence, per-scenario result,
   scenario summaries, statistics trade report, portfolio bootstraps, folds,
   exposure, cost sensitivity, ledger audit, benchmark rows and container,
   gap-stop report, regime report/context rows, daily curve rows, and event/
   trade canonical records all have exact allowed key sets and required types.
3. **Exact built-in types:** `_require_str`, `_require_int`, `_require_bool`,
   finite-float helpers, and canonical decimal helpers use exact `type(...)`
   checks, rejecting `bool` as integer, numeric strings, `Decimal` in JSON
   report fields, dict/list subclasses, and `str` subclasses (including the
   `DecisionStr` bypass from Stage 3AZ). Exact-JSON pre-scan rejects non-JSON
   object types and non-string keys.
4. **No ignored fields:** trade-report, cost-sensitivity, ledger-audit, and
   all other nested sections are validated field-for-field against evidence
   rather than ignored. Derived values (folds, daily curve, portfolio counts,
   trade stats, scenario summaries, ledger audit) are recomputed and compared.
5. **Detached validated artifact:** canonical trade/event records, validated
   curve, derived gap report, and deep-copied regime analysis are newly
   constructed values distinct from input containers. The frozen
   `ValidatedSourceArtifact` dataclass prevents attribute reassignment, and
   Stage 3BA tests verify post-validation input mutation cannot alter the
   validated values.
6. **Metric schema alignment:** `metrics._trade_summary_row` now includes
   `entry_notional_sum`, `planned_risk_sum`, and `win_count` so emitted
   summary rows match the exact validator schema and can be independently
   reconciled.

## Regression coverage

Stage 3BA tests cover unexpected/missing top-level keys, unexpected keys in
trade report, cost sensitivity, ledger audit, candidate, scenario evidence,
scenario result, benchmarks, portfolio bootstraps, folds, exposure, and gap
report; exact JSON type mutations; `str` subclass decision rejection;
source-artifact decision `PASS` rejection; validated-artifact immutability;
and regime/trades/events/curve detachment. The promoted Stage 3AZ schema and
aliasing tests now assert rejection and detachment directly.
