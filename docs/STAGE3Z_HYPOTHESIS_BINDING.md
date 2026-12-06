# Stage 3Z — Hypothesis Binding Verification

## Binding mechanism

`ExperimentSubmission` carries `hypothesis_id` and `hypothesis_version`. At
submission, `resolve_hypothesis_binding()` calls `require_version()` and records
`hypothesis_definition_fingerprint` on the experiment row.

### Binding properties

1. The experiment binds to an exact `hypothesis_id` + `hypothesis_version` +
   `hypothesis_definition_fingerprint`.
2. `require_version()` re-verifies the stored definition against its fingerprint
   on every read.
3. The service deliberately ignores hypothesis status — no lifecycle state is
   treated as authorization.
4. An unknown or mismatched version is rejected before any candle data is loaded.
5. The binding is immutable: it cannot be changed after registration.

### Code path

```
ExperimentSubmission (hypothesis_id, hypothesis_version)
  → resolve_hypothesis_binding()
    → require_version() (re-verifies fingerprint)
    → records hypothesis_definition_fingerprint on ExperimentRecord
```

### Verification

- `resolve_hypothesis_binding()` exists and is called during submission.
- `require_version()` re-verifies the stored definition.
- The binding is recorded in `ExperimentRecord` columns.
- The binding is also recorded in the run manifest under `market.hypothesis`.

Status: VERIFIED (code structure; no real records created).
