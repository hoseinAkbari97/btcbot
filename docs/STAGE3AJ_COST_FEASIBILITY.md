# Stage 3AJ — Cost Feasibility & Minimum-Edge Gate

**Status:** FROZEN SPECIFICATION (research only; no strategy implementation)  
**Date:** 2026-12-15  
**Depends on:** `docs/STAGE3AH_HISTORICAL_VALIDATION.md`, `docs/STAGE3AI_INDEPENDENT_AUDIT.md`, `docs/research/stage3ai/stage3ai_audit.json`  
**Machine-readable companion:** `docs/research/stage3aj/stage3aj_preregistration.json`

## 1. Why this gate exists

Stage 3AH/3AI established that the three frozen DEMO strategies have no demonstrated edge after realistic costs:

| Strategy (1h, 2021-01-01..2024-07-01) | Gross edge / round trip (bp of notional) | Friction / round trip (bp of notional) | Edge / friction | Net result |
|---|---:|---:|---:|---:|
| Donchian breakout | +4.29 bp | 61.98 bp | 6.9% | -55.55% |
| MA trend | -3.62 bp | 61.95 bp | negative | -91.51% |
| Mean reversion | +2.06 bp | 61.97 bp | 3.3% | -73.94% |

Costs consumed 59.69–86.47% of initial capital. Turnover was 157–448 round trips/year. Fees were 80.65% of total cost. The gross signal was near zero; friction dominated.

The gate below is designed so a future candidate cannot pass because of a positive backtest return alone. It must clear the economic cost hurdle with margin, and the evidence must be statistically and operationally defensible.

## 2. Cost model (explicitly measured vs. estimated)

### 2.1 Components

Every round trip is **one entry + one exit**. Each leg pays:

| Component | Applied to | Basis | Evidence status |
|---|---|---|---|
| Exchange fee | traded notional, per side | percentage of notional | **Documented (current schedule, retrieved 2026-11-14).** Nobitex base tier: BTCIRT 0.25%/0.25% maker/taker; BTCUSDT 0.10%/0.13% maker/taker. Market orders are taker. Historical 2021–2026 fee tier and the account's actual tier are **unknown**. |
| Half-spread | adverse price concession, per side | basis points of price | **Estimated, not measured.** No historical Nobitex bid/ask or depth snapshot is available in this repo. |
| Slippage | adverse price concession, per side | basis points of price | **Estimated, not measured.** No timestamped order/fill history is available. |
| Market impact | adverse price concession, per side | basis points of price | **Estimated, not measured.** Expected to be small at 250–500 USDT notional but venue/size dependent. |
| Funding/borrow | n/a | n/a | **Not applicable** (spot long-only, no leverage). |
| Latency / missed fill | execution quality | modeled as 1-bar latency, next open | **Modeled assumption**, not measured venue latency. |
| Gap-through stop | stop execution | stop fills at open when gapped | **Modeled conservatively**; no stop guarantee. |
| Fee currency / in-kind fee effects | notional | — | **Not modeled.** |
| Taxes / withdrawal / deposit costs | external | — | **Not modeled** (jurisdiction-specific / operational). |

**Not assumed accurate:** the prior "6 bp concession" is treated as a historical model input, not a measured Nobitex fact. It is plausible for liquid BTCUSDT and likely optimistic for thin BTCIRT.

### 2.2 Market/order-type applicability

The intended candidate market is **BTCUSDT** (taker, next 4h open). Therefore the primary fee is **13 bp per side** (0.13% taker). The BTCIRT 25 bp taker fee is a **stress scenario only**; a BTCUSDT pass does **not** transfer to BTCIRT. If the intended market or order type changes, the gate must be re-derived.

### 2.3 Cost scenarios (BTCUSDT, per side / round trip)

| Scenario | Fee | Half-spread | Slippage | Impact | Per side | Round trip |
|---|---:|---:|---:|---:|---:|---:|
| Optimistic but plausible | 13 bp | 2 bp | 2 bp | 0 bp | 17 bp | 34 bp |
| Base case | 13 bp | 5 bp | 5 bp | 2 bp | 25 bp | 50 bp |
| Conservative | 13 bp | 15 bp | 15 bp | 5 bp | 48 bp | 96 bp |

BTCIRT stress (market mismatch, not primary): base 74 bp round trip (25+5+5+2 per side), conservative 120 bp (25+15+15+5 per side).

### 2.4 Three cost views (required)

Let `c_rt` be round-trip cost in basis points of **traded notional** (e.g. 50 bp = 0.50%). Let `N` be round trips/year, `q` be average deployed notional as a fraction of equity, and `T = N*q` be annual turnover (one-sided notional traded / equity; round-trip cost uses 2 legs already inside `c_rt`).

| View | Formula | Optimistic | Base | Conservative |
|---|---|---:|---:|---:|
| Cost per round trip, % of traded notional | `c_rt` | 0.34% | 0.50% | 0.96% |
| Cost per round trip, % of portfolio equity | `c_rt * q` | 0.102% (q=30%) | 0.150% (q=30%) | 0.288% (q=30%) |
| Annual execution cost, % of portfolio equity | `N * c_rt * q` | 1.22% (N=12,q=30%) | 1.80% (N=12,q=30%) | 3.46% (N=12,q=30%) |

The same base case at the failed 1h turnover profile (N=300, q=25%) would be **37.5% of equity per year** — which is why turnover is the dominant term.

## 3. Minimum-edge gate (the feasibility hurdle)

### 3.1 Definitions

- **Gross expectancy (bp / round trip)** = mean(`gross_pnl / entry_notional`) over round trips, in basis points. Gross means before fees/spread/slippage/impact.
- **Net expectancy (R)** = mean(`net_pnl / initial_risk`) over round trips.
- **Lower 95% confidence bound** = the lower bound of a two-sided 95% confidence interval using the dependence-aware method in Section 5.

### 3.2 Hard economic floor (non-negotiable)

A candidate's **test-period gross expectancy point estimate** must be at least:

> **96 bp per round trip of traded notional** (BTCUSDT, conservative all-in cost).

This is not "base cost plus an arbitrary multiplier." It is the **conservative all-in cost** itself: base (50 bp) + the full 46 bp base-to-conservative uncertainty gap for unmeasured spread/slippage/impact. Passing the conservative stack means the decision does not depend on optimistic/base cost assumptions being right. Ratios: 96/50 = 1.92x base; 96/34 = 2.82x optimistic.

### 3.3 Statistical floor (sampling uncertainty)

A candidate's **test-period gross expectancy lower 95% CI bound** must be at least:

> **50 bp per round trip** (BTCUSDT base cost).

This prevents a noisy positive point estimate from passing. The point estimate must clear conservative cost; the lower confidence bound must clear base cost.

### 3.4 Additional gate requirements

| ID | Requirement | Pass | Fail/inconclusive |
|---|---|---|---|
| G1 | Data/no-lookahead audit | all checks pass | any critical finding = FAIL |
| G2 | Sample size | >= 15 test round trips AND >= 25 dev+val round trips | fewer = INCONCLUSIVE (not pass) |
| G3 | Gross edge point estimate (test) | >= 96 bp / round trip | < 96 bp = FAIL |
| G4 | Gross edge lower 95% CI (test) | >= 50 bp / round trip | <= 50 bp = FAIL |
| G5 | Net expectancy (test, base cost) | > 0 and lower 95% CI > 0 | <= 0 or CI crosses 0 = FAIL |
| G6 | Net return (test) | > 0 at base AND conservative cost | <= 0 at either = FAIL |
| G7 | Max drawdown (test) | <= 40% | > 40% = FAIL |
| G8 | Risk limits | exposure <= 50%, risk/trade <= 1%, 1 position, long-only, no leverage | any violation = FAIL |
| G9 | Benchmarks (test, net of costs) | beats cash (0%) AND exposure-matched buy-and-hold | fails either = FAIL |
| G10 | Dependence robustness | block bootstrap and episode-clustered bootstrap agree on sign and significance | disagreement = INCONCLUSIVE |
| G11 | Concentration | no single trade > 50% of gross winning $; report top-3 and ex-top-3 | > 50% = FAIL |
| G12 | Stability | >= 2 of 4 test half-year folds non-negative; no fold > 75% of total net P&L | otherwise FAIL |
| G13 | Cost monotonicity | net return non-increasing as costs rise optimistic->base->conservative | inversion = FAIL (model/error) |
| G14 | Independent audit | accounting/fill/fee/metric identities reproduced | open critical finding = no promotion |

### 3.5 What is explicitly insufficient

- Positive net return alone.
- Positive gross return alone.
- A Sharpe ratio without the cost/gate conditions.
- Passing only the optimistic scenario.
- A result with < 15 test trades.
- Any result obtained after changing rules/parameters because of test data.

## 4. Annual execution-cost / turnover constraint

For a candidate to be economically plausible at base cost (50 bp RT):

| Round trips/year | Avg deployed notional | Annual cost (% equity) | Gross return needed just to break even |
|---:|---:|---:|---:|
| 12 | 30% | 1.80% | 1.80% |
| 24 | 30% | 3.60% | 3.60% |
| 52 | 30% | 7.80% | 7.80% |
| 157 (Donchian-like) | 25% | 24.31% | 24.31% |
| 448 (MA-trend-like) | 25% | 69.44% | 69.44% |

This is the economic reason Stage 3AI's lower-turnover direction is plausible: moving from ~200-400 RT/year to ~10-15 RT/year reduces break-even gross return from tens of percent to ~1.8–3.5%/year (base/conservative at q=30%, N=12).

## 5. Statistical confidence / dependence

Trades are **not** independent observations: BTC returns are serially correlated, volatility clusters, and trend signals produce overlapping holding periods. The evaluation must not use an i.i.d. trade t-test as the primary decision rule.

Primary: **stationary block bootstrap** of daily portfolio returns, mean block length 28 calendar days (168 4h bars), 10,000 resamples, seed 20240101. Sensitivity at 14 and 56 days reported.

Secondary: **episode-clustered bootstrap** of trade R-multiples, cluster = calendar quarter of entry, 10,000 resamples, seed 20240101.

Decision rule: the two treatments must agree on sign and on whether the 95% interval excludes zero for net expectancy. Disagreement => INCONCLUSIVE.

## 6. Power / minimum sample

With alpha=0.05 two-sided, power=0.8 (normal planning approximation):

| Detectable net edge (R/trade) | N required (sigma=1.0R) | N required (sigma=1.5R) |
|---:|---:|---:|
| 0.25R | 125 | 282 |
| 0.50R | 31 | 71 |
| 0.75R | 14 | 32 |
| 1.00R | 8 | 18 |

The 26-trade planning point for the 26-month test can detect a large edge (~0.5R at sigma 1.0R, ~0.75R at sigma 1.5R) but not a small one. Therefore **small-edge pass is impossible by design**; a small positive result is INCONCLUSIVE. This controls false positives at the cost of power.

## 7. Pass / fail summary

**PASS** requires every G1–G14 to pass.  
**FAIL** is any of: gross edge below floor, net expectancy not positive/robust at base, net return non-positive at base or conservative, drawdown/risk-limit breach, fails exposure-matched B&H, concentration failure, instability, cost inversion, or audit failure.  
**INCONCLUSIVE** is: insufficient trades, dependence disagreement, or unresolved data/audit issue. INCONCLUSIVE is not approval for LIVE and not evidence of edge.

## 8. Limitations

- BTCUSDT Binance file is a proxy for Nobitex execution; Nobitex spread/depth/outage/fill behavior is unmeasured.
- Fee schedule is current-documented, not historical-verified for 2021–2026.
- 6 bp historical concession was not calibrated; this gate uses wider explicit scenarios.
- 4h candles hide intrabar path; stop-gap handling is conservative but still modelled.
- The 26-month test gives moderate power only for large effects.
- A pass on BTCUSDT does not authorize BTCIRT or LIVE.
