# Stage 3AN — Development & Validation Evaluation Report

**Stage:** 3AN — Authorized development/validation evaluation  
**Date:** 2026-12-16  
**Candidate:** `btcusdt_4h_donchian_55_20_trend_v1` (Stage 3AJ v1.0.0 spec + v1.0.1 amendment)  
**Candidate implementation commits:** `6df5c79`, `8e78904`  
**Harness freeze commits:** `56dcc3d`, `b832c1a`  
**Evaluation harness:** `backend/app/services/backtest/stage3al/harness.py` (frozen, unchanged)  
**Research-only:** no production registration, no DEMO mutation, no LIVE trading

## 0. Evaluation boundary (strict)

Only the two preregistered authorized periods were loaded and evaluated:

| Period | Start (UTC) | End exclusive (UTC) | Bars | Status |
|---|---|---|---:|---|
| Development | 2021-01-01T00:00:00Z | 2023-01-01T00:00:00Z | 4380 | EVALUATED |
| Validation | 2023-01-01T00:00:00Z | 2024-01-01T00:00:00Z | 2190 | EVALUATED |
| Quarantine | 2024-01-01T00:00:00Z | 2024-07-01T00:00:00Z | — | **NOT EVALUATED** |
| Untouched test | 2024-07-01T00:00:00Z | 2026-09-01T00:00:00Z | — | **NOT EVALUATED** |

The quarantine period and untouched test period were **not accessed, inspected,
summarized, or evaluated**. No candidate metrics, trades, equity curves, or
statistical summaries exist for either period in this stage. The frozen harness
rejects both periods before data load and has no test-period authorization path.

No parameters, rules, indicators, costs, filters, sizing, or execution rules
were changed, optimized, or tuned. No alternative cost scenario was added.

## 1. Frozen-state verification

Verified against the actual repository before execution:

| Check | Value / Result |
|---|---|
| Branch | `main` |
| HEAD at evaluation start | `b832c1a` (clean tree, in sync with `origin/main`) |
| Stage 3AL implementation commits | `6df5c79`, `8e78904` present |
| Stage 3AM harness freeze commits | `56dcc3d`, `b832c1a` present |
| Candidate module SHA-256 | `b9d67969aeaf845d4d474a48cdf2702367e1f7bd229e21edd700a38e307109e6` (match) |
| Harness module SHA-256 | `237a329718837c275ddc307db4c37c13131f097cb9dd604d6eecde66d98f1276` (match) |
| Harness test SHA-256 | `69fa0f32de90a18d08f0422da876f3c56354984591c14ed160ad9438c2a849b7` (match) |
| Harness config SHA-256 | `db1fab74f8db0fa2ebc626bd61a4ee50771ab57f5e875535cf4eef61402b410c` (match) |
| Spec v1.0.0 SHA-256 | `258a569d88411b5931931d046172cd548862b4887fc91cb3f2222fbef8c4c6cc` (match) |
| Amendment v1.0.1 JSON SHA-256 | `0d345f1c6f57fda96f0270f81461565b0d8705f2751987fa7e2f4eddc056fced` (match) |
| Dataset | `backend/data/datasets/BTCUSDT-4h-20210101-20260901.json` |
| Dataset SHA-256 | `35455c60128b536cfb44bdad0228655659aee0a916deda4f0a3eb30ccc24d0aa` (match) |
| Dataset fingerprint | `eceb7971a62d7101` (match) |
| Candidate in production registry | Absent (verified) |

All frozen hashes matched exactly. No frozen artifact was modified.

## 2. Execution and reproducibility

Runner: `backend/scripts/run_stage3an_evaluation.py` (new research artifact;
does not modify the frozen candidate or harness).

- Workers: 1; RAM target 4 GB, hard limit 6 GB; no Docker build.
- Cost scenarios (per side / round trip):

| Scenario | Fee | Half-spread | Slippage | Impact | Per side | Round trip |
|---|---:|---:|---:|---:|---:|---:|
| Optimistic | 13 | 2 | 2 | 0 | 17 | 34 bp |
| Base | 13 | 5 | 5 | 2 | 25 | 50 bp |
| Conservative | 13 | 15 | 15 | 5 | 48 | 96 bp |

- Statistics: stationary block bootstrap of daily returns, 10,000 resamples,
  seed `20240101`, primary block 28 days, sensitivity 14/56 days; episode-clustered
  bootstrap of trade gross bp and net R with cluster = calendar quarter of entry,
  10,000 resamples, seed `20240101`.
- Determinism: two complete independent runs were executed and produced
  **identical** trade ledgers (SHA-256 match) and identical deterministic metrics.
- Cost timing: each round trip has exactly one entry leg and one exit leg; fees
  and adverse price concession are applied once per leg and reconstructed
  explicitly from raw bar prices, fills, and the frozen trade record.
- Trade ledger reconciliation: `final_equity = initial_equity + Σ net_pnl` and
  `gross_before_costs − total_cost = net_pnl` hold within the frozen 6-decimal
  per-trade quantization tolerance. One development-optimistic residual of
  `-0.000003 USDT` (3 micro-USDT over 32 trades) is per-trade 6-decimal
  quantization, not an accounting gap.

Software: Python 3.13, repository frozen modules. Generated at
`2026-12-16` UTC (exact timestamps in the JSON artifacts).

## 3. Development period (2021-01-01 → 2023-01-01)

Charts: `docs/research/stage3an/development_equity_drawdown.svg` (base cost).

### 3.1 Performance

| Metric | Optimistic (34 bp) | Base (50 bp) | Conservative (96 bp) |
|---|---:|---:|---:|
| Initial equity | 1000.000000 | 1000.000000 | 1000.000000 |
| Final equity | 934.383630 | 925.369330 | 874.154437 |
| Gross return (before costs) | -3.7494% | -3.3484% | -4.5005% |
| Net return | -6.5616% | -7.4631% | -12.5846% |
| CAGR | -3.3387% | -3.8064% | -6.5081% |
| Max drawdown | 9.7405% | 10.2516% | 15.1213% |
| Sharpe (daily, ann.) | -0.3844 | -0.4447 | -0.8013 |
| Sortino (daily, ann.) | -0.5461 | -0.6286 | -1.0872 |
| Calmar | -0.3428 | -0.3713 | -0.4304 |

### 3.2 Trading activity

| Metric | Optimistic | Base | Conservative |
|---|---:|---:|---:|
| Round trips | 32 | 32 | 34 |
| Wins / losses | 9 / 23 | 9 / 23 | 7 / 27 |
| Win rate | 28.13% | 28.13% | 20.59% |
| Avg holding | 31.78 bars (127.13 h) | 31.72 bars (126.88 h) | 28.65 bars (114.59 h) |
| Avg gross PnL / trade | -1.171692 | -1.046384 | -1.323675 |
| Avg net PnL / trade | -2.050512 | -2.332208 | -3.701340 |
| Net expectancy (R) | -0.2006 | -0.2309 | -0.3844 |
| Avg exposure | 6.1977% | 6.1583% | 5.7217% |
| Max exposure | 47.0766% | 46.6410% | 44.1596% |
| Avg capital utilization | 6.1977% | 6.1583% | 5.7217% |
| Annualized turnover | 4.1495x | 4.1308x | 4.2394x |

### 3.3 Cost analysis

| Metric | Optimistic | Base | Conservative |
|---|---:|---:|---:|
| Gross PnL before costs | -37.494158 | -33.484280 | -45.004938 |
| Fees | 21.505228 | 21.396148 | 21.894488 |
| Spread share | 3.308494 | 8.229267 | 25.262630 |
| Slippage share | 3.308494 | 8.229267 | 25.262630 |
| Market impact share | 0.000000 | 3.291707 | 8.420877 |
| The above shares are the decomposition of the frozen combined adverse price concession, split by configured component basis points; total adverse = 6.616987 / 19.750242 / 58.946137 respectively. | | | |
| Total execution costs | 28.122215 | 41.146390 | 80.840625 |
| Cost as % of gross profit | n/a (gross PnL negative) | n/a (gross PnL negative) | n/a (gross PnL negative) |
| Cost as % of initial capital | 2.8122% | 4.1146% | 8.0841% |

### 3.4 Statistical analysis (base cost unless noted)

- Gross expectancy per round trip: **-32.83 bp**; cluster bootstrap 95% CI
  `[-227.00, +185.85]` bp (optimistic mean -37.35 bp, CI `[-232.47, +182.06]`;
  conservative mean -49.77 bp, CI `[-238.52, +190.41]`).
- Net expectancy: **-0.2309 R**; cluster bootstrap 95% CI `[-0.6429, +0.2140]` R.
  Optimistic `-0.2006 R` (`[-0.6156, +0.2479]`); conservative `-0.3844 R`
  (`[-0.7832, +0.0963]`).
- Daily-return stationary block bootstrap (28-day): mean `-0.0000976`, 95% CI
  `[-0.0003244, +0.0001546]`. 14-day `[-0.0003516, +0.0001831]`; 56-day
  `[-0.0003009, +0.0001302]`. All intervals include zero and the mean is negative.
- Profit concentration: single largest gross-winning trade = 39.41% of gross
  winning PnL (top-3 = 71.37%; ex-top-3 = 28.63%).
- Largest winning trades (net, base): +55.919884, +34.733860, +9.068118.
- Maximum consecutive losing trades: 6 (base); 8 conservative.
- Four-fold stability (by exit bar): net PnL
  `[-70.727221, +37.360562, -5.536088, -35.727923]`; 1 of 4 folds non-negative;
  stability FAIL.
- Half-year regimes (base, net PnL / trades): 2021H1 `-70.73 / 10`;
  2021H2 `+37.36 / 9`; 2022H1 `-5.54 / 5`; 2022H2 `-35.73 / 8`.

## 4. Validation period (2023-01-01 → 2024-01-01)

Charts: `docs/research/stage3an/validation_equity_drawdown.svg` (base cost).

### 4.1 Performance

| Metric | Optimistic (34 bp) | Base (50 bp) | Conservative (96 bp) |
|---|---:|---:|---:|
| Initial equity | 1000.000000 | 1000.000000 | 1000.000000 |
| Final equity | 1273.993142 | 1265.381496 | 1240.967481 |
| Gross return (before costs) | 29.5956% | 29.7553% | 30.2042% |
| Net return | 27.3993% | 26.5381% | 24.0967% |
| CAGR | 27.4204% | 26.5586% | 24.1151% |
| Max drawdown | 5.2648% | 5.4550% | 5.9992% |
| Sharpe (daily, ann.) | 2.1782 | 2.1151 | 1.9321 |
| Sortino (daily, ann.) | 4.3768 | 4.2028 | 3.7112 |
| Calmar | 5.2082 | 4.8686 | 4.0197 |

### 4.2 Trading activity

| Metric | Optimistic | Base | Conservative |
|---|---:|---:|---:|
| Round trips | 13 | 13 | 13 |
| Wins / losses | 6 / 7 | 6 / 7 | 6 / 7 |
| Win rate | 46.15% | 46.15% | 46.15% |
| Avg holding | 52.23 bars (208.92 h) | 52.23 bars (208.92 h) | 52.00 bars (208.00 h) |
| Avg gross PnL / trade | 22.765855 | 22.888659 | 23.233966 |
| Avg net PnL / trade | 21.076396 | 20.413961 | 18.535960 |
| Net expectancy (R) | 1.9771 | 1.9231 | 1.7684 |
| Avg exposure | 15.1260% | 15.0801% | 14.8923% |
| Max exposure | 59.8893% | 59.6791% | 59.0787% (vs initial 1000; 50.0% of equity at signal) |
| Avg capital utilization | 15.1260% | 15.0801% | 14.8923% |
| Annualized turnover | 6.3186x | 6.2974x | 6.2370x |

### 4.3 Cost analysis

| Metric | Optimistic | Base | Conservative |
|---|---:|---:|---:|
| Gross PnL before costs | 295.956119 | 297.552563 | 302.041564 |
| Fees | 16.795181 | 16.728733 | 16.539894 |
| Spread share | 2.583898 | 6.434306 | 19.086081 |
| Slippage share | 2.583898 | 6.434306 | 19.086081 |
| Market impact share | 0.000000 | 2.573722 | 6.362027 |
| Total adverse price concession | 5.167796 | 15.442334 | 44.534190 |
| Total execution costs | 21.962977 | 32.171067 | 61.074084 |
| Cost as % of gross profit | 7.42% | 10.81% | 20.22% |
| Cost as % of initial capital | 2.1963% | 3.2171% | 6.1074% |

### 4.4 Statistical analysis (base cost unless noted)

- Gross expectancy per round trip: **+496.40 bp**; cluster bootstrap 95% CI
  `[+86.39, +1041.68]` bp (optimistic +493.10, CI `[+83.26, +1039.85]`;
  conservative +505.84, CI `[+95.36, +1046.94]`).
- Net expectancy: **+1.9231 R**; cluster bootstrap 95% CI `[+0.2162, +4.2342]` R.
  Optimistic `+1.9771 R` (`[+0.2748, +4.2883]`); conservative `+1.7684 R`
  (`[+0.0483, +4.0791]`).
- Daily-return stationary block bootstrap (28-day): mean `+0.0006647`, 95% CI
  `[+0.0000214, +0.0014553]`. 14-day `[+0.0000114, +0.0015062]`; 56-day
  `[+0.0000515, +0.0013966]`. At conservative cost, the 14-day and 28-day lower
  bounds cross zero (`-0.0000419`, `-0.0000282`), causing block/cluster
  disagreement (G10 INCONCLUSIVE).
- Profit concentration: single largest gross-winning trade = 41.88% of gross
  winning PnL (top-3 = 79.36%; ex-top-3 = 20.64%).
- Largest winning trades (net, base): +150.438978, +81.611930, +50.265863 —
  top three net winners contribute a large share of the period's gain.
- Maximum consecutive losing trades: 3.
- Four-fold stability (by exit bar): net PnL
  `[+162.065558, -7.355104, +19.174552, +91.496490]`; 3 of 4 folds non-negative;
  max fold share 61.07% (<= 75%); stability PASS.
- Half-year regimes (base, net PnL / trades): 2023H1 `+193.63 / 6`;
  2023H2 `+71.75 / 7`.

## 5. Benchmark comparisons

Benchmarks are net of the same cost scenario and long-only spot. Exposure-matched
buy-and-hold uses the candidate's bar-weighted capital utilization.

### Development (base 50 bp)

| Benchmark | Total return | Notes |
|---|---:|---|
| Cash | 0.0000% | zero exposure |
| Full BTC buy-and-hold | -43.0912% | 100% exposure |
| Exposure-matched BTC buy-and-hold | -2.6527% | 6.1583% avg exposure |
| Candidate | -7.4631% | 6.1583% avg exposure |
| Candidate − cash (absolute) | -7.4631 pp | underperforms cash |
| Candidate − full B&H (absolute) | +35.6281 pp | higher return only because B&H was deeply negative |
| Candidate − risk-matched B&H | -4.8104 pp | **underperforms exposure-matched** |

### Validation (base 50 bp)

| Benchmark | Total return | Notes |
|---|---:|---|
| Cash | 0.0000% | zero exposure |
| Full BTC buy-and-hold | +154.3417% | 100% exposure |
| Exposure-matched BTC buy-and-hold | +23.2733% | 15.0801% avg exposure |
| Candidate | +26.5381% | 15.0801% avg exposure |
| Candidate − cash (absolute) | +26.5381 pp | above cash |
| Candidate − full B&H (absolute) | -127.8035 pp | far below fully invested B&H |
| Candidate − risk-matched B&H | +3.2648 pp | narrow outperformance |

Lower drawdown than fully invested buy-and-hold is **not** treated as evidence
of superiority; comparisons are made on both absolute and exposure-matched bases.

## 6. Statistical limitations

- Validation has only **13 round trips**; development has **32** (34 under
  conservative costs). These are small samples, below the preregistered 15-trade
  floor for validation. Confidence intervals are wide and must not be read as
  precise.
- Episode clustering uses calendar-quarter entry time: development has only
  ~8 clusters and validation only ~4 clusters. Cluster-bootstrap percentile
  intervals with very few clusters under-cover and are unreliable; they are
  reported as the preregistered method, not as strong evidence.
- Trade outcomes are dependent (serially correlated returns, volatility
  clustering, overlapping holding periods); i.i.d. trade t-tests are not used.
- Profit concentration is high in both periods (top-3 gross wins = 71.37% dev,
  79.36% validation); validation performance is driven by a few large winners.
- Regime contrast is stark: development is net-negative (1 of 4 folds positive),
  validation is net-positive (3 of 4 folds positive). They disagree in sign and
  should not be pooled into a single favorable conclusion.
- Block-bootstrap intervals are sensitive to cost scenario; the conservative
  validation interval crosses zero at 14/28-day blocks.
- A positive validation point estimate with 13 trades is not evidence of a
  robust edge.

## 7. Frozen acceptance criteria (G1–G14)

Decisions are computed with the frozen harness `decision_from_metrics` and
Stage 3AM protocol. Per-period harness decisions are `INCONCLUSIVE` in the raw
JSON because `dev_val_trade_count` is populated only on combination; the gate
statuses below apply the frozen criteria. Development fails hard gates; validation
is INCONCLUSIVE under G2 (and G10 conservative).

| Gate | Requirement | Development | Validation |
|---|---|---|---|
| G1 | Data/no-lookahead audit | PASS | PASS |
| G2 | >=15 trades in period AND >=25 dev+val | PASS on count (32) | **INCONCLUSIVE** (13 < 15); dev+val = 45/47 >= 25 |
| G3 | Gross expectancy >= 96 bp | **FAIL** (-32.83 bp base) | point PASS (+496.40 bp) |
| G4 | Gross lower 95% CI > 50 bp | **FAIL** (-227.00 bp base) | point PASS (+86.39 bp base) |
| G5 | Net expectancy > 0 and CI low > 0 (base) | **FAIL** (-0.2309 R; low -0.6429) | point PASS (+1.9231 R; low +0.2162) |
| G6 | Net return > 0 at base and conservative | **FAIL** (-7.46%, -12.58%) | point PASS (+26.54%, +24.10%) |
| G7 | Max drawdown <= 40% | PASS (10.25%) | PASS (5.46%) |
| G8 | Exposure <= 50%, risk <= 1%, 1 position, long-only, no leverage | PASS on ledger; harness True | **OPEN/FAIL flag**: harness `risk_limits_ok=False`; ledger shows exposure <= 49.9998% of equity at signal, risk <= 0.9988%. Harness compares notional to 50% of fixed initial equity. See audit. |
| G9 | Beat cash and exposure-matched B&H | **FAIL** (below both under base) | point PASS under base (+26.54% vs 0% and +23.27%) |
| G10 | Block and cluster agree on sign/significance | PASS (both negative/non-significant) | base/optimistic PASS; **conservative INCONCLUSIVE** (block CI crosses zero, cluster CI positive) |
| G11 | Single trade <= 50% of gross wins; report top-3/ex-top-3 | PASS (39.41%; top-3 71.37%) | PASS (41.88%; top-3 79.36%) |
| G12 | >=2 of 4 folds non-negative; no fold > 75% net PnL | **FAIL** (1 of 4 positive) | point PASS (3 of 4; max 61.07%) |
| G13 | Cost monotonicity optimistic >= base >= conservative | PASS | PASS |
| G14 | Independent audit identities reproduced | PASS with noted 3e-6 rounding residual | PASS; G8 harness-check finding open |

**Development satisfies none of the economic gates (G3, G4, G5, G6, G9, G12
FAIL). Validation is below the minimum trade count and relies on a small number
of highly concentrated trades; its point estimate cannot pass G2/G10/G14.**
Across development and validation the candidate fails the preregistered
robustness requirement (opposite signs, development deeply net-negative).

## 8. Final decision

**REJECT CANDIDATE**

This is not an authorization for Stage 3AO promotion or for any evaluation of
the quarantine or untouched test period. No candidate changes will be made from
these results. The quarantine and untouched test periods remain unused and
uninspected.
