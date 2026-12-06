# Stage 3Z — Registration Safety Verification

## Registration-only workflow

`POST /api/v1/experiments/register` validates the following before persisting:

1. Hypothesis binding (if provided): `resolve_hypothesis_binding()` checks `hypothesis_id`,
   `hypothesis_version`, and `hypothesis_definition_fingerprint` against the stored record.
2. Interval policy: `validate_interval_policy()` checks the measured interval against
   the frozen policy.
3. Source/ingestion identity: `resolve_ingestion_identity()` checks source enabled, report
   passed, fingerprint, and version.
4. Candle selection: `load_experiment_selection()` loads bounded candles, checks counts,
   duplicates, order, gaps, warm-up, and `max_candles`.
5. Preflight: `run_preflight()` checks all data quality gates.
6. Strategy registration and capability: strategy name must be registered; capabilities
   must match.

After all gates pass, an `ExperimentRecord` is persisted with `status=REGISTERED`.

## Registration does NOT

- Invoke `run_backtest()`.
- Invoke the evaluation service.
- Invoke the manifest writer.
- Create a backtest run, equity curve, or trade ledger.
- Represent the experiment as executed or evaluated.

## Idempotency

Repeated registration with the same definition returns the same `experiment_id`
and sets `reused=True`.

## execute_registered() deny-by-default

- Raises `PermissionError` unless `authorized=True`.
- Requires an authorization reference accepted by `AuthorizationGate`.
- No real execution path exists in Stage 3Z.

## Verification

| Test | Result |
| --- | --- |
| `test_registration_does_not_invoke_runner` | PASSED |
| `test_registration_idempotent` | PASSED |
| `test_registration_missing_source_rejected` | PASSED |
| `test_registration_truncation_rejected` | PASSED |
| `test_execute_registered_denies_by_default` | PASSED |

Status: VERIFIED (code + tests; no real records created).
