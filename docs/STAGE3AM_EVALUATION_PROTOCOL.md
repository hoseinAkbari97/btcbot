# Stage 3AM — Authorized Evaluation Protocol

**Status:** FROZEN PROTOCOL v1.0.0  
**Applies to:** `btcusdt_4h_donchian_55_20_trend_v1`  
**Authority:** `docs/STAGE3AJ_COST_FEASIBILITY.md` (G1–G14)  
**Machine-readable config:** `docs/research/stage3al/stage3am_harness_config.json`

This protocol defines how a later stage may evaluate the frozen candidate.
Stage 3AM itself did **not** execute any of these steps on real candles. The
only executions in Stage 3AM used synthetic deterministic fixtures.

## 1. Preconditions

Before any authorized run:

1. Confirm clean git tree and record repository commit.
2. Confirm the candidate module hash is
   `b9d67969aeaf845d4d474a48cdf2702367e1f7bd229e21edd700a38e307109e6`.
3. Confirm the harness module hash is
   `237a329718837c275ddc307db4c37c13131f097cb9dd604d6eecde66d98f1276`.
4. Confirm the dataset is
   `backend/data/datasets/BTCUSDT-4h-20210101-20260901.json` with SHA-256
   `35455c60128b536cfb44bdad0228655659aee0a916deda4f0a3eb30ccc24d0aa` and
   fingerprint `eceb7971a62d7101`.
5. Confirm the candidate is absent from production registries and DEMO defaults.
6. Use exactly one worker, a 4 GB RAM target, and a 6 GB hard limit.
7. Do not build Docker images and do not start production bots or LIVE services.

## 2. Authorized data access

| Split | Window (UTC) | Stage 3AM authorization |
|---|---|---|
| development | `2021-01-01T00:00:00Z` .. `2023-01-01T00:00:00Z` | authorized for dev/val evaluation |
| validation | `2023-01-01T00:00:00Z` .. `2024-01-01T00:00:00Z` | authorized for dev/val evaluation |
| quarantine_2024h1_stage3ah_test | `2024-01-01T00:00:00Z` .. `2024-07-01T00:00:00Z` | forbidden |
| test_untouched | `2024-07-01T00:00:00Z` .. `2026-09-01T00:00:00Z` | forbidden; no release mechanism in v1.0.0 |

`load_authorized_candles()` checks the pinned dataset path/hash/fingerprint,
rejects unknown periods, rejects quarantine/test labels, rejects any range that
overlaps a forbidden split, and calls the frozen loader with
`allow_test_period=False`. `evaluate_candles()` repeats timestamp-based guard
checks so a mislabeled synthetic call cannot smuggle forbidden dates.

## 3. Per-period run

For each authorized period, run `run_authorized_evaluation(period=...)` once per
cost scenario, or call `evaluate_candles()` on candles returned by the authorized
loader. The harness itself computes the base, optimistic, and conservative
scenarios in one deterministic call.

Cost scenarios (basis points per side / round trip):

| Scenario | Fee | Half-spread | Slippage | Impact | Per side | Round trip |
|---|---:|---:|---:|---:|---:|---:|
| optimistic | 13 | 2 | 2 | 0 | 17 | 34 |
| base | 13 | 5 | 5 | 2 | 25 | 50 |
| conservative | 13 | 15 | 15 | 5 | 48 | 96 |

Mapping: `fee_rate = fee_bp / 10000`; the three adverse components are summed
into `spread_rate` (with `slippage_rate = 0`) and applied to every fill by the
frozen `apply_slippage` primitive. No threshold may be lowered.

## 4. Trade accounting

For each round trip the artifact records raw entry/exit prices, adverse fills,
fees, size, notional, planned and effective risk, stop price/distance, cap
binding, and exit reason.

The harness reports:

- `gross_before_costs = net_pnl + explicit_fees + adverse_price_concession`;
- `modeled_total_cost = explicit_fees + adverse_price_concession`;
- reconciliation: `gross_before_costs - modeled_total_cost ~= net_pnl` within
  the frozen six-decimal rounding tolerance.

The frozen Stage 3AL `gross_pnl` field is retained unchanged in the trade record
but is not used as the preregistered before-cost gross because it is derived
from adverse-adjusted fills.

## 5. Equity, drawdown, and portfolio returns

1. Build a per-bar mark-to-market curve from initial equity, realized net P&L,
   and unrealized P&L on the open position.
2. Max drawdown is the largest peak-to-trough fraction of that curve, including
   the initial equity peak and end-of-data liquidation.
3. Collapse the curve to the last 4h mark of each UTC day.
4. Compute simple daily returns.
5. Stationary block bootstrap of the daily-return mean: 10,000 resamples, seed
   `20240101`, mean block length 28 days; report 14- and 56-day sensitivity.
6. Report two-sided 95% percentile intervals.

## 6. Trade statistics

- Gross expectancy: mean(`gross_before_costs / entry_notional * 10000`) in bp.
- Net expectancy: mean(`net_pnl / planned_risk_amount`) in R.
- Episode-clustered bootstrap: cluster = calendar quarter of entry time,
  10,000 resamples, seed `20240101`; two-sided 95% percentile interval.
- Profit concentration: largest positive gross trade / sum of positive gross
  trades. Also report top-3 share and ex-top-3 share.
- Stability: four consecutive folds by exit bar; require at least two
  non-negative net-P&L folds and no fold above 75% of total net P&L.
- Missing values are represented as `null`; missing evidence is never read as a
  pass.

## 7. Benchmarks

All benchmarks are net of the same cost scenario and long-only spot:

- cash: zero exposure, final equity unchanged;
- `buy_and_hold_full`: 100% exposure from the first open to the final close;
- `buy_and_hold_risk_matched`: exposure equal to candidate bar-weighted capital
  utilization, capped at 100%;
- candidate.

Benchmark accounting identity:
`final_equity = initial_equity + gross_before_costs - modeled_total_cost`.

## 8. Gate mapping

| Gate | Requirement | Harness field(s) | Failure handling |
|---|---|---|---|
| G1 | Data/no-lookahead audit | split guards, integrity checks, synthetic future-mutation tests | critical finding = FAIL |
| G2 | Sample size | `trade_count >= 15`, `dev_val_trade_count >= 25` | INCONCLUSIVE |
| G3 | Gross point estimate | `gross_expectancy_bp >= 96` | FAIL |
| G4 | Gross lower 95% CI | `gross_expectancy_ci_low_bp > 50` | FAIL |
| G5 | Net expectancy at base | `net_expectancy_r > 0`, `net_expectancy_ci_low_r > 0` | FAIL |
| G6 | Net return | base and conservative `> 0` | FAIL |
| G7 | Drawdown | `max_drawdown <= 0.40` | FAIL |
| G8 | Risk limits | 50% exposure, 1% target risk, one position, long-only, no leverage | FAIL |
| G9 | Benchmarks | candidate net return beats cash and exposure-matched B&H | FAIL |
| G10 | Dependence robustness | block and cluster agree on sign and significance | INCONCLUSIVE |
| G11 | Concentration | single trade `<= 50%` of gross wins; top-3/ex-top-3 reported | FAIL |
| G12 | Stability | at least 2 of 4 folds non-negative; no fold `> 75%` of net P&L | FAIL |
| G13 | Cost monotonicity | optimistic `>=` base `>=` conservative net return | FAIL |
| G14 | Independent audit | accounting/fill/fee/metric identities reproduced | open finding = no promotion |

`PASS` requires every gate. A positive point estimate alone never passes.
Block/cluster disagreement or an insufficient sample yields `INCONCLUSIVE`,
which is not approval for promotion.

## 9. Development/validation sequence

1. Run development and validation separately; retain both structured artifacts.
2. Call `combine_authorized_period_results(dev, val)` to populate the G2
   `dev_val_trade_count` and recompute the decision.
3. Audit both artifacts against Section 8. Do not change parameters, rules,
   costs, splits, or statistical settings after seeing results.
4. Publish artifacts and hashes. Any parameter change starts a new registered
   version; it is not a silent amendment to v1.0.1.

## 10. Untouched test period

This harness has **no test-period authorization**. The quarantine period and
the untouched test period are rejected before data load, and no caller flag can
enable them. A future version must add a separately audited, versioned, one-time
authorization mechanism before any test read. Until then the final period stays
unread for evaluation purposes.

## 11. Prohibited activity

No ML, AI, genetic algorithm, automated parameter search, optimization loop,
futures, leverage, shorting, DEMO mutation, LIVE trading, Docker build, or
historical performance inspection is permitted under this protocol.
