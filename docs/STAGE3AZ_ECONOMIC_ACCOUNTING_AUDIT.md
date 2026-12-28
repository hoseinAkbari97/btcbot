# Stage 3AZ Economic and Accounting Audit (R3)

## Decision for R3

**STAGE3AX-R3 is independently verified RESOLVED.** Positive-value, fill,
fee/cost, PnL, R, risk, sizing, cash, curve/ledger, and final-liquidation
invariants are enforced with exact `Decimal` arithmetic and documented
tolerances. However, the independent audit found one new high-severity residual
(F2): open-position mark-to-market values satisfy arithmetic/equity identities
but are not bound to candle closes or execution evidence, so rewritten marks
can change drawdown, G7, and the combined decision without changing trades,
events, cash, or final equity.

## Audited source locations

- `integrity.py:176-230` — context-free canonical decimal parsing.
- `integrity.py:327-558`, `559-706` — canonical trade/event parsing and
  lifecycle reconciliation.
- `integrity.py:974-1027` — event economics.
- `integrity.py:1029-1161` — `_validate_trade_economics`.
- `integrity.py:1163-1249` — `_validate_sizing_and_cap` and `_risk_limits_ok`.
- `integrity.py:1271-1408` — `_validate_curve_ledger`.
- `integrity.py:1410-1455` — `_validate_scenario_result`.
- `integrity.py:2116-2268` — source artifact economic pipeline.
- `backend/app/services/backtest/stage3as/execution.py`,
  `backend/app/services/backtest/stage3as/metrics.py`,
  `backend/app/services/backtest/stage3as/gates.py:250-300` — execution
  contract, statistics, and G6/G7 consumption of evidence.

## Explicit equations, quanta, and tolerances

All monetary/price/quantity values are parsed from canonical decimal strings
and computed with `Decimal`; binary floats, bools, NaN/Infinity strings,
malformed strings, and alternate types are rejected for trade fields.

Quantization and tolerances used by the implementation and independently
checked by Stage 3AZ:

| Constant | Value | Justification |
| --- | --- | --- |
| `_PRICE_QUANTUM` / `Q` | `0.000001` (`6 dp`, `ROUND_HALF_UP`) | Frozen artifact serialization precision for prices, notional, fees, PnL, costs, risk. |
| `_QUANTITY_STEP` | `0.000001` (`ROUND_DOWN` floor) | Frozen quantity step; prevents fractional over-risk sizing. |
| `_COMPONENT_TOLERANCE` | `0.000005` | Five 6-dp quanta allows independent 6-dp rounding/component allocation of spread, slippage, and impact against reference notional while total cost remains exact. |
| `_RISK_LIMIT_TOLERANCE` | `0.000001` | One 6-dp quantum guard on `>=10` notional, risk/exposure/cash inequality, and sizing boundary comparisons. |
| `_FLOAT_TOLERANCE` | `1e-15` | Tolerance for comparing a derived Python `float` report field to the float of the exact Decimal-derived value. It is tight; however its NaN behavior is F1. |
| Exact identities | no tolerance | Fills, notional, fees, fee sum, cost-component/total-cost sum, gross/net/R, planned risk, risk amount, curve balances, equity, final cash, scenario final equity/net sum, benchmark arithmetic. |

Principal equations (with `q6` = quantize 6 dp `ROUND_HALF_UP`,
`floor6` = floor to 0.000001):

- Entry fill: `entry_price = q6(entry_ref * (1 + adverse_rate))`.
- Exit fill: `exit_price = q6(exit_ref * (1 - adverse_rate))`.
- Stop fill: `stop_fill = q6(stop_trigger * (1 - adverse_rate))`.
- Stop trigger: `stop_trigger = q6(entry_price - 2 * signal_atr)`.
- Entry notional: `entry_notional = q6(quantity * entry_price)`;
  minimum notional `>= 10`.
- Entry/exit fees: `entry_fee = q6(entry_notional * fee_rate)`,
  `exit_fee = q6(exit_notional * fee_rate)`,
  `exit_notional = q6(quantity * exit_price)`.
- Cost components: `spread = reference_notional * half_spread_rate`,
  `slippage = reference_notional * slippage_rate`,
  `impact = reference_notional * impact_rate` within `5e-6`, where
  `reference_notional = quantity * (entry_ref + exit_ref)`; zero impact is
  required when the frozen scenario impact rate is zero (optimistic only).
- Total cost: `total_cost = q6(entry_fee + exit_fee + spread + slippage + impact)`.
- Gross PnL: `gross = q6((exit_ref - entry_ref) * quantity)`.
- Net PnL cash identity:
  `net = q6((exit_notional - exit_fee) - (entry_notional + entry_fee))` and
  `net = q6(gross - total_cost)`.
- Realized R: `realized_r = q6(net / planned_risk_amount)`.
- Planned risk: `planned_risk_amount = cash_before_entry * 0.01` exactly.
- Sizing candidates:
  `risk = planned / (entry_price - stop_fill)`,
  `exposure = cash_before_entry * 0.50 / entry_price`,
  `cash = cash_before_entry / (entry_price * (1 + fee_rate))`;
  `quantity = floor6(min(candidates))`, `cap_binding` is sorted `+`-joined
  names attaining the minimum.
- Risk/notional: `initial_risk = q6(quantity * (entry_price - stop_fill)) <= planned`;
  `effective_risk_pct = q6(initial_risk / (planned / 0.01)) <= 0.01`;
  `entry_notional <= 0.50 * cash_before_entry`;
  `entry_notional + entry_fee <= cash_before_entry`.
- Curve/ledger replay starts at cash `1000`; entry subtracts
  `entry_notional + entry_fee`; exit adds `q6(quantity * exit_price) - exit_fee`;
  flat rows have `position_value == 0`; open rows have positive
  `position_value = q6(quantity * implied_mark)` with positive finite implied
  mark; each row satisfies `equity == cash + position_value`; final cash and
  final row equity equal `1000 + sum(net_pnl)`.
- Exposure metrics: average and maximum `position_value / equity` per curve
  row; `max_entry_notional_fraction = max(entry_notional / signal_equity)`;
  `bar_weighted_capital_utilization = min(1, sum(entry_notional * bars_held) / (1000 * period_bars))`.

## Independently calculated synthetic examples

The Stage 3AZ fixture builder (`backend/tests/_stage3az_independent_fixtures.py`)
recomputes every field from these formulas without importing the Stage 3AY
helper module. The test suite independently re-derives values from raw inputs.

### Profitable base scenario (hand calculation)

Inputs: `entry_ref=250`, `exit_ref=260` (target), `atr=2.5`, base adverse rate
`0.0012`, fee rate `0.0013`, planned risk `1%` of cash `1000 = 10`.

- `entry_price = q6(250 * 1.0012) = 250.300000`
- `stop_trigger = 250.300000 - 2*2.5 = 245.300000`;
  `stop_fill = q6(245.3 * 0.9988) = 245.005640`
- `risk_unit = 5.294360`; `risk_qty = 10/5.29436 = 1.888802423...`;
  `exposure_qty = 500/250.3 = 1.997602...`;
  `cash_qty = 1000/(250.3*1.0013) = 3.990018...`;
  binding `risk`, `quantity = floor6(1.888802423...) = 1.888802`
- `entry_notional = q6(1.888802 * 250.3) = 472.767141`;
  `entry_fee = q6(472.767141 * 0.0013) = 0.614597`
- `exit_price = q6(260 * 0.9988) = 259.688000`;
  `exit_notional = q6(1.888802 * 259.688) = 490.570854`;
  `exit_fee = q6(490.570854 * 0.0013) = 0.637742`; `fees = 1.252246`
- `gross = q6((260-250)*1.888802) = 18.888020`
- `spread/slippage/impact` base allocations sum to `1.155947`;
  `total_cost = 2.408193`
- `net = q6((490.570854-0.637742) - (472.767141+0.614597)) = 16.479827`
  and `q6(18.888020 - 2.408193) = 16.479827`
- `realized_r = q6(16.479827 / 10) = 1.647983`;
  final equity `1016.479827`.

These exact values are asserted by
`test_independent_accounting_equations_and_exact_example`.

### Losing gap-through-stop scenarios (independently calculated)

Same entry sizing (`entry_price=250.300000`, `quantity=1.888802`,
`entry_notional=472.767141`, `entry_fee=0.614597`, `initial_stop_fill=245.005640`,
`initial_risk=9.999998`, `planned_risk=10.00`). The frozen cross-scenario
validator requires `exit_reference_price <= stop_trigger` in every scenario;
therefore base-cost stop-loss fixtures at `exit_ref=245.0` and `230.0` are
gap-through stops in base.

| Quantity | Near-gap (`exit_ref=245`) | Severe gap (`exit_ref=230`) |
| --- | --- | --- |
| `exit_price` | `244.706000` | `229.724000` |
| `exit_notional` | `462.159053` | `433.903151` |
| `exit_fee` | `0.600862` | `0.564074` |
| `gross_pnl` | `-9.444010` | `-37.776040` |
| `fees` | `1.215459` | `1.178671` |
| `total_cost` | `2.337408` | `2.266621` |
| `net_pnl` | `-11.781418` | `-40.042661` |
| `realized_r` | `-1.178142` | `-4.004266` |
| `gap_through_stop_loss_beyond_initial_risk` | `1.781420` | `30.042663` |
| final equity / final curve equity | `988.218582` | `959.957339` |

`test_independent_losing_stop_and_gap_trade_equations` validates both losing
artifacts and checks these accounting identities, gap classification, final
equity, curve final equity, and that optimistic `impact_cost == 0.000000` is
accepted while base/conservative impact is positive.

### Zero-cost and cost-monotonic checks

The frozen optimistic scenario explicitly has `impact_bp=0`, so a zero impact
component is valid and is enforced (`costs.impact_rate == 0` requires
`impact_cost == 0`). The original Stage 3AX zero-cost impossible artifact is
rejected because frozen fee/spread/slippage/impact rates require positive
costs, fills must match adverse formulas, and net must equal both cash and
gross-minus-total-cost identities. All three frozen scenarios are revalidated
independently (`test_r3_all_cost_scenarios_each_revalidated`), and the 60-trade
synthetic positive control confirms optimistic >= base >= conservative
monotonicity.

## Adversarial mutations and outcomes

`test_r3_economic_and_accounting_tampering_rejected` covers 25 trade mutations
on both development and validation sides: negative/zero/off-step quantity;
negative/zero reference prices; fill, notional, gross, fee, component, total
cost, net, R, planned-risk, initial-risk, effective-risk, cap-binding, target,
stop-trigger, stop-fill, exit-reason/reference, float/NaN-string PnL,
holding-bars, and startup-latency violations. Additional tests cover event
economics/lifecycle, scenario curve rows, planned-risk inflation, exposure cap
binding, and all scenario copies. All are rejected before gates.

## New high-severity residual: STAGE3AZ-F2

`_validate_curve_ledger` (`integrity.py:1271-1363`) requires open-position
`position_value > 0`, finite positive implied marks, and
`equity == cash + position_value`, but never checks the implied mark against
the bar's candle close or any canonical execution/market evidence. A serialized
artifact may therefore rewrite every open-bar `position_value` and `equity`
consistently in both `scenario_evidence` and `candidate.mark_to_market_curve`
and update derived benchmark exposure metadata; validation accepts it. For the
40+20 synthetic pair:

- original open mark gives `max_drawdown=0.0`, G7 PASS, decision PASS;
- rewriting marks to `0.000001` gives `max_drawdown=0.47338183947570334`, G7
  FAIL, decision FAIL;
- rewriting marks to `1000000` gives `max_drawdown=0.9989840551880911`, also
  G7 FAIL;
- trades, events, cash, and final equity are unchanged.

`test_stage3az_f2_curve_mark_rewrite_flips_g7_and_combined_decision`
independently reproduces the acceptance and decision flip; strict-xfail
`test_stage3az_f2_gate_decision_must_not_depend_on_unbound_curve_marks`
records the required invariant. This is a real accounting/market-binding
residual, not a failure of the original R3 identities, which still hold

## Residual assessment

The original R3 defect (negative quantity and zero-cost impossible false PASS)
is closed. All implemented economic identities are internally consistent and
independently reproducible. However, F2 means mark-to-market evidence is only
self-consistent and can be forged to manipulate drawdown/G7; combined with F1
(NaN acceptance), F3 (unvalidated regime context), and F4 (schema/aliasing),
the harness is not yet ready for evaluation authorization.
