# Stage 3Z — Decision E: Backtest Execution Authorization

## What execution would do

Execute exactly one backtest of the registered experiment, using the frozen
configuration, dataset, and transaction-cost assumptions.

## What execution would NOT do

- Does **not** run validation, walk-forward, or OOS evaluation.
- Does **not** access reserved data.
- Does **not** modify imported market data.
- Does **not** change strategy parameters or the approved interval.
- Does **not** weaken authorization gates.

## Execution specification

See `docs/STAGE3Z_EXECUTION_REQUEST.md` for the exact specification.

## Approval independence

Approval of A–D does **not** imply approval of E. E is a separate, explicit
owner decision.

## Owner response options

- **E1**: Authorize exactly one run with max_candles = 26280, warmup_bars = 0.
- **E2**: Authorize a modified run (specify changes).
- **E3**: Do not authorize execution.

## Conditions

If APPROVED, decisions A–D must also have been approved and the experiment must
have been registered in `REGISTERED` state. Execution requires a valid
authorization reference accepted by the `AuthorizationGate`.

Status: OWNER DECISION REQUIRED.
