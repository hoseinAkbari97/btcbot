# Stage 3AW Execution Event Reconciliation (Finding B3)

## Finding

`STAGE3AV-B3`: `combine_period_results` did not cross-check
`candidate.events` against `candidate.trades`.  An injected completed trade
contradicting a recorded `entry_skipped` event was accepted and counted.

## Original exploit

Stage 3AV evaluated synthetic candles that produced an `entry_skipped` event
and zero trades, then injected a fabricated completed trade row (and updated
counts/equity) into the artifact.  Because events were ignored, the trade was
counted.

## Root cause

The artifact validator checked trade row signatures, basic period bounds, and
final equity only.  It never reconstructed the frozen execution lifecycle from
events or required fills to support trades uniquely.

## Trust-boundary correction

`backend/app/services/backtest/stage3as/integrity.py` implements canonical event
schema validation and full lifecycle reconciliation:

- Event types are restricted to `entry_signal`, `entry_skipped`, `entry_filled`,
  `exit_scheduled`, and `exit_filled`, each with an exact field schema.
- All decimal event fields use the same exact canonical decimal rules; reason
  and cap tokens use explicit categorical sets; bar indices must be exact
  integers in `[0, bars_processed)`.
- Events must be chronological (non-decreasing bars).
- `reconcile_trades_and_events` reconstructs the lifecycle:
  - `entry_signal` requires no pending entry and no open position, must occur
    after the previous exit bar, and must have a next bar available.
  - `entry_filled` or `entry_skipped` must occur exactly one bar after its
    pending signal.  `entry_skipped` contradicts any completed trade sharing
    the signal bar.
  - A skipped or unfilled signal cannot support a completed trade.
  - Every completed trade must match exactly one `entry_filled` event by signal
    and entry bar; `entry_price`, `quantity`, `stop`, `target`, and
    `cap_binding` must agree with the trade; the pending signal target must
    agree.
  - `exit_scheduled` requires an open position, no duplicate schedule, a next
    bar, agreement with the exit bar, and a compatible reason.
  - `exit_filled` requires an open position, must match the scheduled bar/reason
    when scheduled, must have a schedule for target/trend_break/time_exit,
    may omit it only for stop-loss or end-of-data liquidation, must occur on the
    trade exit bar, and must match reason, fill price, and net PnL.
  - End-of-data liquidation must occur on the final bar.
  - Entry fills and exit fills each support at most one completed trade; reused
    fills are rejected.
  - Artifacts cannot end with an unfilled pending signal or open position; every
    completed trade must have exactly one entry fill and one exit fill.
- Reconciliation runs after duplicate/conflict rejection and period membership,
  before derived counts, gates, and reports.

## Regression tests

Promoted from strict xfail to passing in
`backend/tests/test_stage3av_independent_audit.py`:

- `test_residual_finding_b_injected_trade_contradicting_skipped_event_rejected`

Added in `backend/tests/test_stage3aw_trust_boundary.py`:

- `test_execution_event_lifecycle_violations_rejected` parametrized over
  skipped contradiction, missing entry fill, missing exit fill, duplicate entry
  fill, duplicate exit fill, quantity mismatch, price mismatch, PnL mismatch,
  and reversed event ordering.
- `test_reused_entry_fill_cannot_support_two_completed_trades`
- `test_unfilled_signal_and_unscheduled_exit_rejected`
- `test_duplicate_trade_id_and_unexpected_event_schema_rejected`
- Valid artifacts continue to combine and produce expected G2 outcomes.

## Independent verification evidence

- Injecting a trade against a skipped event, deleting/duplicating fills,
  mismatching quantity/price/PnL, reversing event order, reusing an entry fill,
  leaving a pending signal, or removing a required exit schedule all raise
  `ValueError` before counts or gates are derived.
- Valid artifacts built with coherent event lifecycles pass validation and
  produce derived counts and decisions consistent with their trades/events.
- Existing synthetic target and skipped-order tests pass unchanged in intent.

## Residual risk

Event reconciliation validates consistency between the serialized trades and
serialized events and the frozen lifecycle rules; it does not re-run the
strategy or re-read candles during artifact combination.  A fully fabricated but
internally consistent history still requires provenance from an authorized
evaluation run, and real historical evaluation remains separately gated.
