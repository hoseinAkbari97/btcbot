# Stage 3AT Temporal Integrity Audit

## Scope

This audit examined whether the frozen Stage 3AS harness enforces completed-bar
semantics, exact signal-to-execution latency, no-lookahead invariance, and
chronological ledger updates. Only synthetic 4h candles were used. No historical
OHLCV row was loaded or inspected.

## Verified temporal invariants

| Invariant | Result | Independent evidence |
|---|---|---|
| Only closed candles accepted | VERIFIED | `validate_evaluation_candles` rejects a synthetic list containing `is_closed=False` with `not closed` |
| Strict 4h continuity | VERIFIED | Removing one synthetic 4h bar raises `missing 4h bar`; duplicate/out-of-order timestamps rejected |
| Strict chronological ordering | VERIFIED | Reversed synthetic candles raise `out of order` |
| OHLC sanity | VERIFIED | Synthetic candle with `high < low` rejected |
| Warm-up enforcement | VERIFIED | Truncated 100-bar synthetic history rejected as insufficient warm-up; candidate signal prefix invariance verified |
| Signal uses only completed bars through `t` | VERIFIED | `entry_signal(candles[:t+1], t)` equals full-history signal at `t`; prefix without bar `t` returns `None` |
| Future mutation invariance | VERIFIED | Mutating every synthetic bar after the trade's exit bar left the trade dictionary, fills, PnL, and decision unchanged |
| Next-open entry latency | VERIFIED | Signal at bar 241; fill at bar 242 open with adverse buy cost; no bar-241 fill |
| Close-based exits fill next open | VERIFIED | Target event scheduled at bar 249, exit filled at bar 250 open with adverse sell cost |
| Same-bar active stop | VERIFIED | Gap fixture opens below stop after entry and exits at that bar's open with adverse sell cost; loss retained |
| End-of-data final liquidation | VERIFIED | Fixture with open position at final bar exits via `end_of_data_liquidation` and reconciles final cash |
| Determinism across hash seeds | VERIFIED | Stage 3AT suite identical under `PYTHONHASHSEED=1` and `999` (`21 passed, 4 xfailed` both) |
| Authorization before candidate execution | PARTIAL | Forbidden labels/ranges rejected before candidate run; authorized loader parses full dataset before filtering (Finding C) |

## Candidate behaviors accepted from Stage 3AR

- Stop-trigger quantization to 6 decimal places `ROUND_HALF_UP` was already
  accepted by the Stage 3AR audit as a non-blocking implementation interpretation
  of the frozen price rounding rule. Stage 3AT independent replay used the same
  frozen fill/stop fields and found no accounting mismatch.
- The candidate does not emit a new entry signal on the same bar as an exit
  (`exited_this_bar` suppression). Stage 3AR accepted this as a non-blocking
  interpretation of "no same-bar re-entry after an exit bar". Stage 3AT found no
  Stage 3AP contradiction and did not request a strategy amendment.

## Timing/event visibility

Synthetic event stream for the target fixture:

1. `entry_signal` at bar 241.
2. `entry_filled` at bar 242.
3. `exit_scheduled` at bar 249 (`reason=target`).
4. `exit_filled` at bar 250 (`reason=target`).

Synthetic rejected-entry fixture:

1. `entry_signal` at bar 241.
2. `entry_skipped` at bar 242 (`reason=minimum_target_gross_move`).
3. Any subsequent trade has a later distinct signal bar; the skipped bar-241
   signal is never silently converted into a trade.

## Data authorization and temporal isolation finding

Finding C is a data-boundary issue rather than a lookahead bug: a forbidden
`period` argument is rejected by `assert_period_authorized` before file or hash
access, and forbidden-period candles are never constructed or evaluated.
However, `load_authorized_candles` calls `json.loads(actual_path.read_text())`
before filtering rows, so the JSON parser reads/materializes quarantine and
untouched-test OHLCV values for an authorized development/validation load. That
contradicts its docstring claim that only timestamp metadata is read for skipped
rows.

## Temporal conclusion

Temporal integrity of indicator, signal, entry, exit, stop/gap, and liquidation
logic is independently verified on synthetic data. The only boundary issue is
Finding C's loader-wide JSON parse, which must be corrected or explicitly
approved before historical evaluation authorization.
