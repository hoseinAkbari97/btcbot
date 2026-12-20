# Stage 3AT Accounting and Cost Audit

## Method

The Stage 3AS execution ledger, metrics, benchmarks, and all three frozen cost
scenarios were replayed independently from raw synthetic candles and from
hand-written synthetic trades. No Stage 3AS metric helper was used to generate
expected values. All arithmetic below was recomputed with `Decimal` in
`backend/tests/test_stage3at_independent_audit.py`.

Frozen cost contract (Stage 3AP):

| Scenario | Fee bp/side | Half-spread bp/side | Slippage bp/side | Impact bp/side | Adverse bp/side | Round-trip bp |
|---|---:|---:|---:|---:|---:|---:|
| optimistic | 13 | 2 | 2 | 0 | 4 | 34 |
| base | 13 | 5 | 5 | 2 | 12 | 50 |
| conservative | 13 | 15 | 15 | 5 | 35 | 96 |

Component identities verified: adverse = half-spread + slippage + impact,
round-trip = 2 * (fee + adverse), optimistic impact exactly 0, fee is 13 bp per
executed notional leg.

## Accounting identities checked independently

For each trade:

- Entry reference price `P_ref`; buy fill `P_entry = q(P_ref * (1 + adverse_rate))`.
- Entry notional `N_entry = q(quantity * P_entry)`; entry fee
  `F_entry = q(N_entry * fee_rate)`.
- Exit reference price determined by target close, stop/gap event, or final
  liquidation; sell fill `P_exit = q(P_ref_exit * (1 - adverse_rate))`.
- Exit notional `N_exit = q(quantity * P_exit)`; exit fee
  `F_exit = q(N_exit * fee_rate)`.
- Cash decreases by `N_entry + F_entry` at entry and increases by
  `N_exit - F_exit` at exit.
- Every equity-curve row: `cash_q + position_value_q == equity_q`, where
  `position_value_q = q(quantity * bar.close)` while open and zero while flat.
- `gross_pnl`, `fees = F_entry + F_exit`, spread/slippage/impact components,
  `total_cost = gross_pnl - net_pnl`, and `net_pnl = gross_pnl - total_cost`.
- `realized_r = net_pnl / planned_risk_amount`.
- Final reconciliation: `final_equity == initial_equity + sum(net_pnl)` and
  reconciliation residual zero.

`q()` is 6-decimal-place `ROUND_HALF_UP`; sizing quantizes quantity downward.
These match the frozen Stage 3AQ candidate rounding contract.

## Independent replay results

Synthetic target-exit fixture (one trade, base):

- Entry bar 242, entry reference `131.800000`, entry fill `131.958160`.
- Quantity `3.789079`, entry notional `499.999893`, entry fee `0.650000`.
- Exit reason `target`, exit fee `0.679929`.
- Fees `1.329929`, spread `0.511527`, slippage `0.511525`, impact `0.204610`,
  total cost `2.557591`.
- Gross PnL `24.250106`, net PnL `21.692515`, realized R `2.169252`.
- Scenario final equities / net PnLs:
  - optimistic: `1022.528932` / `22.528932`
  - base: `1021.692515` / `21.692515`
  - conservative: `1017.543701` / `17.543701`
- Replay mismatches: **0 rows / 0 fields** in every scenario.

Synthetic gap-through-stop fixture (one trade, gap below stop after signal):

- Exit reason `stop_loss`; exit reference below initial stop trigger; the
  position is not held to target or end of data.
- Base gross PnL `-42.631758`, net PnL `-45.022249`, realized R `-4.502225`.
- Scenario final equities / net PnLs:
  - optimistic: `955.707338` / `-44.292662`
  - base: `954.977751` / `-45.022249`
  - conservative: `957.327508` / `-42.672492`
- Replay mismatches: **0 rows / 0 fields** in every scenario.
- `gap_through_stop_count == 1`, normal stop count 0, and ledger audit `ok`.

The unexpected conservative final equity exceeding base on the gap fixture was
independently reproduced: it results from fixed 1% risk sizing at lower entry
fill prices and lower quantity in the conservative scenario, not from a replay
or fee-direction error. All three scenario ledgers reconcile exactly.

## Cost monotonicity

On the target trade, net returns strictly satisfy
`optimistic >= base >= conservative` (`2.2528932% >= 2.1692515% >= 1.7543701%`).
Every scenario is computed through the full execution ledger; scenario names
and assumptions are not inferred from summary labels. On the gap-stop loss
fixture, conservative finishes above base because higher entry cost reduces
fixed-risk quantity; G13 independently reports `FAIL` there, confirming the gate
detects non-monotonic scenario returns rather than assuming monotonicity.

Finding A matters here: the harness API can replace `default_cost_scenario` and
run optimistic or conservative as the primary statistics scenario. The cost
formulas themselves remain correct, but the frozen primary-cost binding is not
enforced by `EvaluationConfig.validate`.

## Metrics independently recomputed

Hand-built four-trade fixture (entry notionals 1000/1000/2000/1000, planned
risk 100/50/100/100, gross 100/40/-20/30, net 80/10/-40/0):

- `gross_expectancy_bp = (1000 + 400 - 100 + 300)/4 = 400 bp`.
- `net_expectancy_r = (0.8 + 0.2 - 0.4 + 0)/4 = 0.15`.
- Totals: gross `150.000000`, net `50.000000`, fees `45.000000`, spread
  `19.000000`, slippage `19.000000`, impact `17.000000`, total cost
  `100.000000`, planned risk sum `350.000000`.
- Gross winning dollars `170.000000`; top-1 share `100/170`; top-3 share `1.0`;
  ex-top-3 share `0.0`; ex-top-3 net PnL `-40.000000`; win rate `0.5`;
  entry quarters `2021-Q1`, `2021-Q2`, `2021-Q3`.

Daily curve / drawdown fixture (`1000,1010,990,1020,1020,1000,1005`):

- Daily dates `2021-01-01`, `2021-01-02`; daily return `0.005`.
- Worst peak-to-trough is `1010 -> 990`, so max drawdown `20/1010`.

Fold fixture (100 bars, 4 folds, boundaries `[0,25,50,75,100]`):

- Fold PnLs `20,10,5,5`, total 40, shares `[0.5,0.25,0.125,0.125]` -> PASS.
- A 100% concentrated fold fails (max share 1.0 > 0.75).
- Fewer than two non-negative folds fails; non-positive total fails.
- Out-of-range exit index raises.

Bootstrap fixtures:

- Independent Python `random.Random` reference reproduces exact stationary block
  and entry-quarter clustered percentile intervals, means, and null/empty
  behavior for 250-resample probes.
- Stage 3AS config fixes primary block to 28 days, sensitivity 14/28/56 days,
  10,000 resamples, seed 20240101.

Benchmarks:

- Independent cash and exposure-matched/full buy-and-hold arithmetic
  (entry/exit fills, notional, fees, allocated equity, final equity) matched
  harness results for all three cost scenarios and exposure fraction 0.25.
- Hand-built/Stage 3AS exposure matched return for the synthetic target fixture
  is `0.007040069`, candidate base net return `0.021692515`, full buy-and-hold
  final equity base `1395.809050`.

## Skipped/rejected orders and final liquidation

- A synthetic entry whose execution-bar open is too far above target produces
  `entry_skipped` at bar 242 with reason `minimum_target_gross_move`; no trade
  is silently fabricated for that signal. Later unrelated signals remain visible
  with their own events and trades.
- A fixture where the position remains open at the end of data shows
  `end_of_data_liquidation`, with exit accounting and final cash reconciled.
- No executed order or rejected/skipped entry disappeared from events or ledger
  records in any probe.

## Accounting conclusion

Accounting, fills, fees, adverse costs, cash, equity, metrics, benchmarks,
gaps, and liquidation reproduce independently and satisfy the preregistered
identities. Conditional only on resolving Finding A's frozen-configuration
enforcement so primary cost and initial equity cannot be silently replaced.
