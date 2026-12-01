# Stage 3L pre-registration design

## Purpose

Add a minimal, additive pre-registration control so an experiment definition is bound to an exact immutable hypothesis version at creation time. This is **not** hypothesis approval, not authorization, and not experiment execution.

## Design

### Binding fields

Add optional fields to experiment submission/configuration:

- `hypothesis_id` (nullable string matching `hy_<32 hex>`)
- `hypothesis_version` (nullable integer, 1..10000)
- `hypothesis_definition_fingerprint` (resolved by the service; not client-supplied)

Both client fields must be provided together or both omitted. Existing experiments remain valid with all three values null.

### Immutability

- Binding is captured in `ExperimentRecord.configuration` and persisted in dedicated columns `hypothesis_id`, `hypothesis_version`, and `hypothesis_definition_fingerprint`.
- `configuration_fingerprint` includes the two client-supplied binding fields because they are part of the frozen configuration. The resolved fingerprint is stored separately and is never rewritten by lifecycle transitions.
- No API updates these fields after creation. Existing lifecycle transitions do not mutate configuration or binding columns.

### Validation at creation

If binding is present, creation validates:

1. Hypothesis exists.
2. Requested version exists and belongs to that hypothesis.
3. The stored definition verifies against its immutable definition fingerprint.
4. Invalid, missing, mismatched, or integrity-failed references reject the experiment at the `hypothesis` stage before candle access or execution.

The service does **not** require hypothesis status to be approved/supported; it records the exact version for traceability. Owner approval remains external. No foreign key was added to `experiments.hypothesis_id`: the reference is validated and fingerprinted at creation, but a nullable non-FK column avoids destructive cascade behavior and preserves historical rows.

### Provenance and traceability

- Experiment retrieval/status/evaluation responses include `hypothesis_id`, `hypothesis_version`, and `hypothesis_definition_fingerprint` when available; `ExperimentResultResponse` carries these through `experiment`.
- The run manifest records the same triple under `market.hypothesis`, with the resolved fingerprint named `definition_fingerprint`.
- Existing hypothesis links can still cross-reference experiments/runs/reports; this additive binding does not create or alter links automatically.

### API/UI

- `POST /api/v1/experiments` accepts optional `hypothesis_id` and `hypothesis_version`.
- Experiment list/detail/status/evaluation responses expose the binding triple.
- Frontend experiment form allows optional hypothesis ID/version input and requires both or neither; the detail page displays the exact binding or an explicit "Not bound" gap.

### Backward compatibility

- Existing rows: new columns nullable; no backfill.
- Existing clients: fields optional and ignored when absent.
- Historical experiments without binding display "Not bound".
- No historical records modified.

### Migration

Alembic revision `20261201_0011` adds nullable `hypothesis_id`, `hypothesis_version`, and `hypothesis_definition_fingerprint` columns to `experiments` plus one non-unique index on `(hypothesis_id, hypothesis_version)`. No data rewrite.

## Non-goals / rejected alternatives

- No automatic hypothesis status change.
- No blocking all experiments without hypothesis; would break compatibility and exceeds minimal control.
- No mutable hypothesis snapshot copied into experiment; immutable version reference is sufficient and safer.
- No authorization coupling.

## Risks

- Binding can still reference a draft hypothesis; this is acceptable because it is traceability, not approval.
- The reference is deliberately not a database foreign key, so later deletion outside this workflow would not alter the experiment. The stored definition fingerprint still identifies the exact reviewed version; availability is checked at creation only.
- UI must avoid implying that a bound hypothesis is approved; the form text explicitly says binding never grants authorization.
