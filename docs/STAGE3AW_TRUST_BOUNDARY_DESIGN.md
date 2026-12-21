# Stage 3AW Trust-Boundary Design

## Purpose

Stage 3AW corrects the five residual defects recorded by the Stage 3AV
independent re-audit (`STAGE3AV-A1`, `STAGE3AV-A2`, `STAGE3AV-B1`,
`STAGE3AV-B2`, `STAGE3AV-B3`) in the Stage 3AS evaluation harness.  The work is
limited to integrity and trust-boundary enforcement in
`backend/app/services/backtest/stage3as/`.  Strategy behavior, cost scenarios,
sample floors, split boundaries, gates, and every frozen Stage 3AP/3AQ/3AR/3AS
economic assumption are unchanged.

## Trust boundary

The harness accepts four categories of inputs:

1. A caller-supplied `EvaluationConfig`.
2. Serialized source-period artifacts supplied to `combine_period_results`.
3. Candle fixtures supplied to `evaluate_candles` (synthetic only in Stage 3AW).
4. Historical dataset rows, only through explicitly authorized future entry
   points; Stage 3AW executes none of these.

The boundary treats every caller-supplied object as untrusted until it has been
validated by module-level functions.  Instance methods on configuration objects
and artifact-provided claims (counts, split metadata, quarter metadata, event
lists, trade rows) are never trusted as authority.

## Unified pipeline order

`combine_period_results` and the shared `validate_source_artifact` pipeline
apply checks in this fixed order:

1. Validate the exact frozen configuration with module-level
   `validate_config` / `FROZEN_CONFIG`.
2. Validate artifact schema and provenance: required top-level sections,
   harness/statistics/benchmark versions, strategy identity, Stage 3AP
   preregistration hash, frozen primary cost scenario, frozen cost table,
   decision enum, and complete embedded configuration.
3. Recompute the canonical configuration identity from the actual embedded
   fields and compare it with the frozen canonical JSON/hash; a copied
   `config_hash` cannot bless modified fields.
4. Validate and canonicalize every trade row and event row using exact
   decimal, UTC timestamp, integer, and categorical rules.
5. Reject duplicate trade identifiers, duplicate semantic execution identities,
   and conflicting records claiming the same execution identity.
6. Validate period metadata against the frozen Stage 3AP split boundaries and
   expected bar counts, then derive membership solely from the canonical entry
   timestamp and frozen boundaries.
7. Reconcile every completed trade against the full execution-event lifecycle
   (signal, fill/skip, schedule, fill, ordering, quantities, prices, PnL,
   uniqueness).
8. Only after all checks pass: derive counts, samples, gates, and reports.

`validate_config` is called first in every public evaluation entry point and in
every lower-level helper that accepts configuration or precedes data access:

- `evaluate_candles`
- `combine_period_results`
- `run_authorized_evaluation`
- `run_authorized_development_and_validation`
- `reproducibility_manifest`
- `load_authorized_candles`
- `validate_evaluation_candles`
- `build_gate_table`
- `trade_statistics`
- `portfolio_bootstraps`
- `fold_statistics`
- `risk_limits_ok`

## Configuration contract

`EvaluationConfig` remains a frozen dataclass with the same field values and
the same canonical configuration hash:

`7da3ab21ddb0454fd601d7af19b987db640fc0746cf33c8e38f7ac732b465510`

Validation now requires exact type identity (`type(config) is EvaluationConfig`)
before reading fields.  Forged subclasses, proxies, and subclasses overriding
`validate`, `canonical_dict`, `canonical_json`, or `config_hash` are rejected
without invoking any overridden method or property.  Canonical extraction uses
`dataclasses.asdict` on the exact instance and the explicit literal frozen field
map, never unvalidated attacker-controlled accessors.  Nested mutable globals
(`FROZEN_COST_SCENARIOS`, `SPLITS`, `AUTHORIZED_PERIODS`, `FORBIDDEN_PERIODS`)
are compared against the import-time frozen canonical JSON, so post-import
mutation is detected.  Emitted artifact cost tables are deep copies.

## Artifact contract

Every source artifact must contain the complete artifact schema and the
complete embedded configuration.  The artifact configuration is validated field
by field against the frozen values, including nested cost scenarios, split
boundaries and authorization flags, period lists, and the preregistration hash.
Canonical identity is reconstructed independently from the observed fields; the
declared `config_hash` must equal that reconstructed identity and the frozen
hash.

Trades use canonical semantic identity based on exact decimal values, canonical
UTC timestamps, canonical bar indices, and explicit categorical tokens.  Binary
floats, NaN/Infinity, ambiguous naive timestamps, invalid categorical values,
unknown fields, and missing fields are rejected.

Source period membership is derived from the frozen Stage 3AP boundaries and
the canonical entry execution timestamp only:

- development: `[2021-01-01T00:00:00+00:00, 2023-01-01T00:00:00+00:00)`
- validation: `[2023-01-01T00:00:00+00:00, 2024-01-01T00:00:00+00:00)`
- quarantine: `[2024-01-01T00:00:00+00:00, 2024-07-01T00:00:00+00:00)`
- untouched test: `[2024-07-01T00:00:00+00:00, 2026-09-01T00:00:00+00:00)`

Fabricated split metadata, wrong bar counts, forbidden labels, or trades whose
entry timestamp is outside the source window are rejected.

Execution events are reconciled against completed trades 1:1 for the full
lifecycle.  Skipped or unfilled orders cannot become trades; every completed
trade must have exactly one supporting entry fill and one supporting exit fill;
fills cannot be missing, duplicated, or reused; quantities, prices, stop/target,
reason, schedule, and net PnL must agree; event ordering and bar/timestamp
rules must be consistent.

## Error and API policy

- Configuration violations raise `FrozenConfigurationError` (a `ValueError`).
- Artifact schema, identity, period, duplicate, and lifecycle violations raise
  `ValueError` with a specific reason.
- Existing public function signatures and gate semantics are preserved; the
  removed `sample_size` override remains absent.
- No helper silently falls back to defaults or repairs untrusted data.

## Preserved assumptions

- Stage 3AP preregistration SHA-256:
  `a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484`
- Stage 3AQ candidate SHA-256:
  `6f3635715b4f65362b3019dcd0d22b3d237c121fb8777825eac714b08b40c8a6`
- Initial equity: 1000 USDT; primary scenario: `base`; round-trip costs:
  optimistic 34 bp, base 50 bp, conservative 96 bp.
- Sample admissibility floors 40/15; PASS floors 60/20/8; all gates unchanged.
- Stage 3AS/3AT/3AU/3AV historical artifacts and documents preserved.

## Residual risk and non-goals

- This is an in-process Python trust boundary, not an operating-system security
  sandbox.  An attacker who can arbitrarily monkeypatch the running interpreter
  after validation is outside the threat model.
- Provenance-bound source artifact reports that cannot be recomputed without
  candles (for example scenario summary returns, gap reports, benchmark returns,
  and mark-to-market curves) remain inputs to combined reporting after their
  schema/config/trade/event checks pass.  They are not used to bypass counts,
  config identity, period membership, or trade/event reconciliation.
- Stage 3AW does not authorize or execute historical evaluation, quarantine
  access, untouched-period access, or Stage 3AX.  Independent re-audit of the
  re-frozen harness remains required.
