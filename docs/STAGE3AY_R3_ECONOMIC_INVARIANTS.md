# Stage 3AY R3 — Economic, Accounting, Ledger, and Risk Invariants

## Finding

**STAGE3AX-R3 (high):** trade/event validation omitted economic sign and
accounting identities. Negative quantity was accepted, and 40 development +
20 validation zero-cost trades with gross=net=20 plus forged report claims
produced a false G1–G14 `PASS`.

## Root cause

Canonical parsing verified schema, identity, period membership, and lifecycle
consistency but did not enforce meaningful prices/quantities, frozen fill/fee/
cost formulas, PnL identities, sizing/risk caps, or ledger/curve reconciliation.
Combination trusted report flags instead of recomputing economic evidence.

## Enforced invariants

All monetary/price/quantity calculations use exact `Decimal` arithmetic. JSON
decimal fields pass through context-free canonical string parsing; binary
floats, booleans, NaN/Infinity, malformed strings, and alternate types are
rejected.

### Numeric quantization and tolerances

- Money/price quantization: 6 decimal places (`_PRICE_QUANTUM = 0.000001`,
  `ROUND_HALF_UP`).
- Quantity floor step: `0.000001` (`ROUND_DOWN`).
- Cost-component allocation tolerance: `0.000005`
  (`_COMPONENT_TOLERANCE`) to allow exact 6-dp allocation among spread,
  slippage, and impact; total cost must still equal exact sum of components.
- Risk limit tolerance: `0.000001` (`_RISK_LIMIT_TOLERANCE`) for derived
  risk/exposure/cash boundary comparisons.
- Derived report float comparison tolerance: `1e-15` (`_FLOAT_TOLERANCE`) for
  Python `float` statistics/returns computed from canonical evidence.
- Exact identities (no tolerance): fills, notional, fees, component/total cost
  sum, gross/net PnL identities, realized R at 6 dp, risk amount at 6 dp,
  planned risk-to-signal-equity relation, curve balances/equity/final cash,
  scenario final equity and net PnL sum, benchmark cash arithmetic, gap-report
  values.

### Trade and event economics

For every trade in every frozen cost scenario:

- `entry_reference_price`, `entry_price`, `exit_reference_price`, `exit_price`,
  `quantity`, `initial_stop_trigger`, `initial_stop_fill`, `target_price`,
  `planned_risk_amount`, `initial_risk_amount`, and
  `effective_risk_at_entry_pct` must be finite and strictly positive.
- Adverse fills must equal `entry_ref * (1 + adverse_rate)` and
  `exit_ref * (1 - adverse_rate)` at 6 dp.
- Quantity must be on the frozen step; entry notional must equal
  `quantity * entry_price`; minimum notional is `10` USDT within the documented
  tolerance.
- Entry/exit fees equal notional times frozen fee rate; fees equal their sum;
  impact must be zero in the zero-impact scenario; total cost equals
  `fees + spread + slippage + impact`.
- Spread/slippage/impact components must match frozen rates on reference
  notional within the allocation tolerance.
- Gross PnL equals `(exit_ref - entry_ref) * quantity`; net PnL equals exact
  entry/exit cash identity and also `gross - total_cost`; realized R equals
  `net / planned_risk`.
- Initial risk equals `quantity * (entry_price - initial_stop_fill)`;
  effective risk equals risk amount divided by signal equity; initial risk must
  not exceed planned risk; effective risk must not exceed 1%.
- Stop fill equals `stop_trigger * (1 - adverse_rate)`; stop trigger matches
  signed entry-minus-2-ATR from the matched signal event; target matches the
  signal target and frozen 2% minimum-move floor.
- Stop-loss exit reference must not exceed stop trigger; non-stop exits must be
  above stop trigger.
- Entry signals, fills, applies/skips, scheduled exits, and exits must satisfy
  the frozen lifecycle and economic event schemas; skipped min-notional events
  cannot report contradictory quantity/notional.

### Sizing, risk, exposure, and cash constraints

For each trade, using actual ledger `cash_before_entry` replayed from the
period start:

- `planned_risk_amount` must equal exactly `1% * cash_before_entry`; inflating
  planned risk to relax caps is rejected.
- Risk, exposure (50% of signal equity / entry price), and cash (available cash
  / `(entry_price * (1 + fee_rate))`) candidates are recomputed.
- `cap_binding` must equal the sorted `+`-joined names of minimum candidates;
  quantity must equal the step floor of the minimum candidate.
- Entry notional must not exceed 50% of signal equity; entry notional plus
  entry fee must not exceed signal equity or available cash.
- Risk limits aggregate must be true for all trades across all scenarios with
  non-overlapping trades and all above constraints.

### Curve, ledger, and scenario reconciliation

Each scenario artifact contains one curve row per period bar with exact UTC
timestamp and `{timestamp, cash, position_value, equity}` schema. Validation:

- starts cash at frozen `1000`, applies each entry `-notional - entry_fee` and
  exit `+quantity*exit_price - exit_fee`;
- rejects multiple simultaneous positions, entry while open, exit while flat,
  mismatched trade/exit pairing, open position at end, and any row whose cash
  differs from the replayed ledger;
- rejects negative cash/position/equity, zero position when flat, non-positive
  mark-to-market while open, inconsistent MTM quantity/mark conversion, and
  violated `equity == cash + position_value`;
- requires final curve cash and final row equity to equal scenario final equity;
- recomputes exposure metrics from curve/trades using actual signal equity;
- requires scenario final equity to equal `1000 + sum(net_pnl)`, reconciliation
  flag true, residual zero, and base scenario to equal candidate trades/events/
  curve/equity.

### Report and benchmark invariants

Scenario summaries, cost sensitivity, risk flag, ledger audit, benchmark rows
(including risk-matched/exposure-matched alias), candidate exposure fields,
gap-stop report, and regime report must all match recomputed canonical
evidence; forged booleans, returns, counts, balances, or flags are rejected.

## Before/after evidence

- **Before (Stage 3AX):** negative quantity accepted; zero-cost impossible
  40/20 artifacts with forged favorable reports yielded `PASS`.
- **After (Stage 3AY):** the 35-variant economic mutation matrix is rejected
  across all trade copies; zero-cost impossible artifacts are rejected before
  gates; planned-risk inflation and wrong signal equity are rejected; curve/
  ledger/exposure identity tampering is rejected; positive coherent artifacts
  still validate and yield expected `INCONCLUSIVE` for short samples and `PASS`
  for a valid 40/20/8-quarter synthetic sample with full scenario cost
  monotonicity.

## Residual risk

Invariants verify serialized artifact self-consistency and frozen formulas.
Actual market-data provenance (for example whether a benchmark reference price
actually equals a historical candle) requires candle re-reading at the loader/
evaluation boundary and is not performed during combination. This is a
documented boundary limitation, not a claim-trust bypass: no source report field
consumed by combined gates/evidence is trusted without canonical validation.
