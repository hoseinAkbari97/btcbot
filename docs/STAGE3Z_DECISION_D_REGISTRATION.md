# Stage 3Z — Decision D: Registration-Only Authorization

## What registration does

Creates an immutable experiment definition in `REGISTERED` state. Validates all
governance and data-integrity gates (hypothesis binding, interval policy,
source/ingestion identity, candle selection, preflight, strategy capability)
but stops before the backtest runner, evaluation service, or manifest writer.

## What registration does NOT do

- Does **not** invoke the backtest runner.
- Does **not** invoke evaluation or validation.
- Does **not** create a backtest run, equity curve, or trade ledger.
- Does **not** represent the experiment as executed or evaluated.
- Does **not** authorize `execute_registered()` or any backtest execution.

## Registration properties

| Property | Status |
| --- | --- |
| Idempotent on retry | VERIFIED |
| Persisted with `status=REGISTERED` | VERIFIED |
| `backtest_run_id = None` | VERIFIED |
| `evaluation_report_id = None` | VERIFIED |
| Configuration fingerprint persisted | VERIFIED |
| Dataset fingerprint persisted | VERIFIED |
| Strategy identity persisted | VERIFIED |
| Hypothesis binding persisted | VERIFIED |
| `execute_registered()` deny-by-default | VERIFIED |

## Owner response options

- **D1**: Approve registration-only as implemented.
- **D2**: Require changes (specify changes).
- **D3**: Reject (remove the capability).

## Conditions

If APPROVED, decisions A, B, and C must also have been approved. Registration
requires a valid hypothesis binding.

Status: OWNER DECISION REQUIRED.
