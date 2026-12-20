# Stage 3AR — Execution and Accounting Audit

**Candidate:** `btcusdt_4h_trend_pullback_continuation_v1` v1.0.0  
**Audited source:** `backend/app/services/backtest/stage3aq/btcusdt_4h_trend_pullback_continuation.py` at SHA-256 `6f3635715b4f65362b3019dcd0d22b3d237c121fb8777825eac714b08b40c8a6`  
**Independent tests:** `backend/tests/test_stage3ar_independent_audit.py` at SHA-256 `fafce6d8737cb0c622958bdd90e11b2c491cfbc2fd1042a393a992e04d8464ff`  
**Decision:** PASS

## 1. Temporal execution map

The runner processes each completed bar in this deterministic order:

1. If a close-based exit was scheduled on the prior completed bar, execute it at
   this bar's open. If this bar opens at or below the stop trigger, the stop takes
   precedence and fills at the open.
2. If a one-bar entry signal is pending, execute at this bar's open after:
   - adverse buy fill price quantization,
   - `target_price >= E * 1.02` check,
   - positive stop trigger check,
   - final sizing and `size * E >= 10.0 USDT` check,
   - fee-aware cash check.
3. Intrabar stop check for any open position, including a position entered on this
   bar. Gap open fills at open; otherwise trigger fills at `S_trigger`.
4. Final-bar end-of-data liquidation at final close if position still open.
5. Completed-close exit scheduling (target, trend break, time) and completed-close
   entry signal generation, both with non-overlapping guards.

No entry or close-based exit executes before its signal. No future bar enters an
earlier indicator or decision. Signals and exits are strictly separated by one
4-hour bar of latency except intrabar stops, which are active from the entry bar
onward as specified.

## 2. Fill prices and costs

For every trade:

- Entry reference price is raw `open[t+1]`.
- Entry execution price is
  `quantize(reference * (1 + adverse_rate), 0.000001, ROUND_HALF_UP)`.
- Exit reference price is raw next-open or gap-open or stop trigger or final close,
  depending on exit path.
- Exit execution price is
  `quantize(reference * (1 - adverse_rate), 0.000001, ROUND_HALF_UP)`.
- Entry notional is `quantize(quantity * entry_price)`.
- Exit notional is `quantize(quantity * exit_price)`.
- Entry fee and exit fee are each `quantize(notional * 0.0013)`.
- Entry adverse dollar amount is `entry_notional - quantity * entry_reference`.
- Exit adverse dollar amount is `quantity * exit_reference - exit_notional`.
- Adverse dollars are split into non-negative spread, slippage, and impact components
  from the frozen per-side rates, with the sub-micro rounding residual allocated
  without making any component negative; optimistic impact remains exactly zero.

Each leg applies its adverse concession once and its fee once. There is no second
application inside gross PnL, no fee netting across legs, and no cost omission on
gap stops, end-of-data liquidation, or target/trend/time exits.

## 3. Stop and target semantics verified

- Stop trigger is fixed at entry from signal-bar ATR20; never trailed or widened.
- Entry-bar stop is evaluated on the entry bar.
- Gap through stop fills at the gap open, not at the stop trigger; normal stop fills
  at the trigger; equality triggers.
- Stop priority overrides target, trend-break, time exit, and a pending next-open
  close-based exit.
- Target requires a completed close at or above the fixed target; intrabar high does
  not fill; exit occurs at next open with adverse sell and sell fee.
- Trend-break requires completed close strictly below that bar's SMA200; next-open
  fill.
- Time exit uses `current_bar_index - entry_bar_index >= 60` at completed close;
  next-open fill.
- End-of-data liquidates at final close with adverse sell and sell fee if no stop
  occurred first.

## 4. Position sizing and risk verification

Independently recomputed in tests:

- `planned_risk = equity_at_signal_close * 0.01` (no premature quantization; non-round
  equity test confirms exact `10.00000001` on `1000.000001`).
- `risk_per_unit = E - S_fill`.
- `raw_size = planned_risk / risk_per_unit`.
- `exposure_size = 0.50 * equity / E`.
- `cash_size = cash / (E * (1 + 0.0013))`.
- `size = floor_to_step(min(...), 0.000001)`.
- Minimum notional uses exact `size * E >= 10.0`; boundary test places equity just
  below/above the independent threshold and confirms skip vs entry.
- Exposure-bound fixture and risk-bound fixture each match independent expected
  quantity and binding cap.
- Effective risk is reported from unrounded `size * (E - S_fill) / equity` and stays
  at or below 1%.
- Gap-through stop loss exceeds initial risk amount and realized R is below -1 in
  the independent gap test; the loss is not modeled away.

## 5. Ledger and intermediate accounting

The audit checked both identity and intermediate cash behavior:

Per trade:

```
fees        = entry_fee + exit_fee
total_cost  = fees + spread + slippage + impact
gross_pnl   = quantize((exit_reference - entry_reference) * quantity)
net_pnl     = quantize((exit_notional - exit_fee) - (entry_notional + entry_fee))
net_pnl     = gross_pnl - total_cost
```

Every trade in the independent single-trade and multi-trade fixtures satisfies these
identities across optimistic, base, and conservative scenarios.

Intermediate equity-curve checks:

- Entry bar cash change equals `-(entry_notional + entry_fee)`.
- Exit bar cash change equals `+(exit_notional - exit_fee)`.
- On close-based exit bars, position value is zero in the equity curve.
- Trades do not overlap; a later entry signal occurs only after the prior exit bar.
- Starting from initial equity, replaying every trade's net PnL reproduces both the
  final cash and the reported final equity.
- `final_equity = initial_equity + sum(net_trade_pnl)` holds with zero residual.

The implementation therefore does not merely satisfy the final reconciliation
identity while hiding incorrect intermediate accounting. Cash, executed notionals,
fees, and cost components are mutually consistent at each event.

## 6. Cost-model verification

| Scenario | Frozen round trip | Verified components | Applied direction | Result |
|---|---:|---|---|---|
| Optimistic | 34 bp | 13 fee + 2 half-spread + 2 slippage + 0 impact per side | Buy +, sell - | PASS |
| Base | 50 bp | 13 fee + 5 half-spread + 5 slippage + 2 impact per side | Buy +, sell - | PASS |
| Conservative | 96 bp | 13 fee + 15 half-spread + 15 slippage + 5 impact per side | Buy +, sell - | PASS |

Independent tests verify component values against nominal reference notional rates
within sub-micro accounting rounding (tolerance 5e-6 USDT/unit-scale on synthetic
fixtures), non-negativity, additivity, exact fee recomputation, and exact zero
impact for the optimistic scenario. No inconsistency was found between the frozen
cost table, implementation rates, and ledger components.

## 7. Findings

No blocking execution or accounting defects remain after the audit corrections.
Non-blocking notes:

1. Gap-through stops are fully reflected in realized net PnL/R and are derivable
   from the ledger via `exit_reason == "stop_loss"` and
   `exit_reference_price < initial_stop_trigger`; Stage 3AS reporting must present
   those trades separately.
2. Stop trigger is quantized to the frozen 1e-6 price quantum; this is consistent
   with the specification's price-rounding rule and is preserved in the audit
   traceability.
3. The fee-aware cash cap is implemented literally and independently verified, but
   under a flat-only, 50%-exposure-capped single-position design with equity equal
   to cash it is structurally looser than the exposure cap; it remains a defensive
   constraint and does not change frozen behavior.
