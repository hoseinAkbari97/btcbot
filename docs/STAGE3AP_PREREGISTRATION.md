# Stage 3AP — Preregistration

**Stage:** 3AP  
**Strategy:** `btcusdt_4h_trend_pullback_continuation_v1`  
**Version:** 1.0.0  
**Freeze date:** 2026-12-16  
**Machine-readable specification:** `docs/research/stage3ap/preregistration.json`  
**Machine-readable SHA-256:** `a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484`  
**Status:** FROZEN — specification only; implementation and evaluation are NOT
authorized by this document.

## 1. Freeze statement

This preregistration was written **before** any implementation, backtest,
parameter sweep, optimization, machine learning, or historical performance
evaluation of the candidate. It fixes the hypothesis, data, rules, parameters,
costs, periods, statistics and acceptance criteria.

After this freeze, the following invalidate the experiment unless a new
versioned preregistration is created and the reason documented:

- changing any entry, exit, stop, target, sizing, cost or data rule;
- changing any fixed parameter;
- changing the evaluation periods or warm-up;
- changing the statistical method, seeds, gates or sample thresholds;
- adding or removing a filter after seeing results;
- using quarantine or untouched-test data;
- modifying the evaluation code after results are observed.

The strategy is not approved for historical evaluation merely because it is
preregistered. A separate explicit authorization is required.

## 2. Economic hypothesis

In an established BTC uptrend, short-horizon overreaction and liquidity demand
can push price at least 4% below its recent 30-bar high. A completed up-bar
after such a pullback is evidence that selling pressure has abated. Buying that
stabilization and targeting the prior 30-bar high is a liquidity-provision/
continuation hypothesis.

The mechanism is economically motivated but **not demonstrated**. Prior
repository strategies from different families did not establish durable
post-cost edge; that is a caution about the venue, not evidence about this
candidate.

## 3. Strategy specification

The exact rules are in `STAGE3AP_SELECTED_STRATEGY_SPEC.md` and the JSON. The
fixed elements are:

| Element | Value |
|---|---|
| Timeframe | 4h, UTC, completed bars |
| Direction | Long-only spot |
| Positions | 1 maximum, no pyramiding |
| Uptrend | `close[t] > SMA200[t]` and `SMA200[t] > SMA200[t-30]` |
| Pullback | `close[t] <= 0.96 * prior_high_30[t]` |
| Stabilization | `close[t] > close[t-1]` |
| Entry | Next bar open with adverse buy cost |
| Minimum target move | `target_price >= E * 1.02` |
| Stop | `E - 2.0 * ATR20[t]`, fixed |
| Target | Prior 30-bar high, fixed at signal |
| Trend exit | Completed close below SMA200 |
| Time exit | 60 bars |
| Risk per trade | 1% of signal-close equity |
| Maximum exposure | 50% of signal-close equity |
| Minimum notional | 10 USDT |
| Warm-up | 230 bars per period |
| Fees | 13 bp per side |
| Costs | 34 / 50 / 96 bp round trip |

## 4. Data and periods

| Period | Start | End exclusive | Bars | Authorization |
|---|---|---|---:|---|
| Development | `2021-01-01T00:00:00Z` | `2023-01-01T00:00:00Z` | 4,380 | Evaluation only after explicit authorization |
| Validation | `2023-01-01T00:00:00Z` | `2024-01-01T00:00:00Z` | 2,190 | Evaluation only after explicit authorization |
| Quarantine | `2024-01-01T00:00:00Z` | `2024-07-01T00:00:00Z` | — | **FORBIDDEN** |
| Untouched test | `2024-07-01T00:00:00Z` | `2026-09-01T00:00:00Z` | — | **FORBIDDEN** |

Dataset SHA-256:
`35455c60128b536cfb44bdad0228655659aee0a916deda4f0a3eb30ccc24d0aa`.
Dataset fingerprint: `eceb7971a62d7101`.

Each period is warmed up independently with 230 bars. No indicator state crosses
the development/validation boundary. Development strictly precedes validation.
The untouched test is never used for design, selection, acceptance, or rescue.

## 5. Evaluation design

### 5.1 Chronological separation

- Development is used first for a clean, single-pass evaluation of the frozen
  candidate.
- Validation is evaluated only after the development result is recorded and
  frozen.
- The candidate is not revised between periods.
- No period may be re-used to select a variant.

### 5.2 Lookahead protection

- Signals use completed bars only.
- Entry fills at `t+1` open; close-based exits at the next open.
- Stops are intrabar and may gap.
- No future high/low/close may enter a signal or size.
- Synthetic future-mutation tests must fail out if the implementation reads
  ahead.

### 5.3 Sample-size requirements

| Category | Total dev+val trades | Validation trades | Entry quarters | Result |
|---|---:|---:|---:|---|
| Below admissibility | < 40 | < 15 | any | INCONCLUSIVE |
| Admissible but below PASS | 40–59 | 15–19 | any | INCONCLUSIVE |
| PASS-eligible | >= 60 | >= 20 | >= 8 | May PASS if all other gates pass |

The 15-trade legacy floor is not treated as proof of adequacy. A positive point
estimate with an insufficient sample is INCONCLUSIVE, not PASS.

Power note: detecting `0.5R` at `sigma = 1.5R` needs roughly 71 trades at 80%
power (normal approximation); `0.75R` needs about 32; `1.0R` needs about 18.
The 60/20 PASS floor is a minimum, not a guarantee of adequate power. The true
sigma is unknown before evaluation.

### 5.4 Confidence intervals and dependence

- Gross expectancy: mean of `gross_pnl_before_costs / entry_notional` in bp per
  round trip.
- Net expectancy: mean of `net_pnl / planned_risk_amount` in R.
- Trade-level CI: episode-clustered bootstrap with **calendar quarter of entry**
  as the cluster; 10,000 resamples; seed `20240101`; 95% two-sided.
- Portfolio CI: stationary block bootstrap of daily portfolio returns; 10,000
  resamples; seed `20240101`; 28 days primary, 14 and 56 days sensitivity.
- Block and cluster methods must agree on sign and significance. Disagreement
  is INCONCLUSIVE.
- No independence assumption is made.

### 5.5 Concentration and stability

- Report top-1 and top-3 gross-win shares and ex-top-3 P&L.
- Top-1 gross-win share must be <= 50%.
- Four equal sequential folds by trade exit index.
- At least 2 of 4 folds non-negative.
- No fold may contribute more than 75% of total net P&L.
- Report half-year and trend/volatility regime behavior without changing rules.

### 5.6 Benchmarks

- Cash (0%).
- Full BTC buy-and-hold.
- Exposure-matched BTC buy-and-hold.
- Candidate net of costs.

The candidate must beat both cash and the exposure-matched benchmark. Beating
cash alone is insufficient. Lower drawdown alone is not outperformance.

### 5.7 Cost sensitivity

Evaluate optimistic 34 bp, base 50 bp, conservative 96 bp per round trip.
Net return must be non-increasing as costs rise. The candidate must be net
positive at base and conservative cost to pass G6. Costs may not be lowered.

## 6. Acceptance criteria

All gates must pass. No gate may be waived after results are seen.

| Gate | Requirement |
|---|---|
| G1 | Data integrity and no-lookahead audit pass |
| G2 | Sample size: >=60 total dev+val round trips, >=20 validation, >=8 entry quarters; below thresholds => INCONCLUSIVE |
| G3 | Gross expectancy point estimate >= 96 bp per round trip |
| G4 | Gross expectancy lower 95% CI > 50 bp |
| G5 | Net expectancy > 0 and lower 95% CI > 0 at base cost |
| G6 | Net return > 0 at base and conservative costs |
| G7 | Max drawdown <= 40% |
| G8 | Exposure <= 50% of signal equity, entry risk/trade <= 1%, one position, long-only, no leverage |
| G9 | Beat cash and exposure-matched BTC buy-and-hold net of costs |
| G10 | Block and episode-clustered bootstrap agree on sign and significance |
| G11 | No single trade > 50% of gross winning dollars; top-3 and ex-top-3 reported |
| G12 | >=2 of 4 folds non-negative; no fold > 75% of total net P&L |
| G13 | Net return non-increasing optimistic -> base -> conservative |
| G14 | Independent audit reproduces accounting, fill, fee and metric identities |

A positive point estimate alone is insufficient. A FAIL on any gate is a
rejection. Insufficient sample or dependence disagreement is INCONCLUSIVE, not
a pass.

## 7. INCONCLUSIVE conditions

The result is INCONCLUSIVE if any of the following holds:

- total dev+val round trips < 60 or validation round trips < 20 or entry
  quarters < 8, even if point estimates are favourable;
- block and cluster bootstrap disagree on sign or significance;
- confidence intervals are too wide to distinguish the economic hurdle from
  zero;
- data gaps, missing fields, non-closed bars, or ambiguous execution prevent a
  clean evaluation;
- the implementation cannot be audited or reproduced.

INCONCLUSIVE is not approval. It does not authorize the untouched test.

## 8. Experiment invalidation conditions

The experiment is invalid if:

- the dataset SHA-256 or fingerprint differs from the frozen values;
- the candidate, harness, spec, or preregistration hash differs from the frozen
  artifact;
- any parameter or rule changes after freeze without a new versioned
  experiment;
- any quarantine or untouched-test period is loaded or evaluated;
- lookahead or future-bar leakage is detected;
- required fields are missing or bars are not closed;
- DEMO/production state or LIVE trading is modified;
- evaluation code changes after results are observed without a new
  preregistration.

## 9. Reproducibility

The implementation must:

- use decimal arithmetic, not binary floats, for prices, quantities and money;
- use the fixed seeds and resample counts above;
- record code commit, dataset hash, configuration hash and environment;
- produce a trade ledger, daily equity curve, cost breakdown, gate table and
  machine-readable result;
- be independently re-runnable from the frozen inputs.

## 10. Known limitations

- Only three authorized years (2021–2023) are available.
- 4h OHLCV hides intrabar path; stop/target fills are modeled, not observed.
- The venue is a Binance-style BTCUSDT proxy, not Nobitex.
- The 4% pullback, 2×ATR stop and 60-bar limit are fixed research choices, not
  optimized values.
- The strategy is long-only spot and regime-dependent; it may sit in cash.
- No order-book, funding, open-interest or liquidation data are available.
- The sample may be too small to estimate a tail-dependent edge reliably.

## 11. Authorization status

- Implementation: **NOT AUTHORIZED**.
- Historical evaluation: **NOT AUTHORIZED**.
- Quarantine access: **NOT AUTHORIZED**.
- Untouched test: **NOT AUTHORIZED**.
- Production/DEMO registration: **NOT AUTHORIZED**.
- LIVE trading: **NOT AUTHORIZED**.

**Research decision:** READY FOR ISOLATED IMPLEMENTATION — specification and
preregistration only. Wait for explicit authorization before implementation or
performance testing.
