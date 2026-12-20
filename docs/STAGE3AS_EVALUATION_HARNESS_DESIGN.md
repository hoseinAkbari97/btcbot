# Stage 3AS — Evaluation Harness Design

**Status:** FROZEN DESIGN  
**Date:** 2026-12-20  
**Stage:** 3AS (isolated strategy-specific historical evaluation harness)  
**Candidate:** `btcusdt_4h_trend_pullback_continuation_v1` v1.0.0  
**Sole authority:** `docs/research/stage3ap/preregistration.json`  
**Preregistration SHA-256:** `a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484`

Stage 3AS builds and freezes the evaluation harness only. It does **not** run a
historical performance evaluation. All Stage 3AS executions use deterministic
synthetic fixtures.

## 1. Purpose and boundaries

The harness consumes the frozen Stage 3AQ candidate without duplicating or
modifying strategy logic. It provides:

- authorization guards for the two authorized splits only;
- strict input validation and no-lookahead enforcement;
- deterministic execution of all three frozen cost scenarios;
- independent ledger, fill, fee, accounting, and metric verification;
- preregistered trade, portfolio, drawdown, concentration, stability, regime,
  and benchmark statistics;
- a machine-readable G1–G14 gate table and decision rule;
- development + validation combination for the G2 sample-size context;
- a reproducibility manifest that records hashes and dataset metadata without
  loading historical OHLCV rows.

Out of scope and prohibited in Stage 3AS:

- loading or inspecting historical OHLCV rows;
- accessing quarantine (`2024-01-01`..`2024-07-01`) or untouched test
  (`2024-07-01`..`2026-09-01`) data;
- producing historical performance metrics, returns, or gate decisions;
- optimizing, tuning, or changing candidate behavior;
- production/DEMO/LIVE registration, database mutation, Docker builds, or
  dependency changes.

## 2. Modules

All harness code is isolated under `backend/app/services/backtest/stage3as/`:

| Module | Responsibility |
|---|---|
| `config.py` | Frozen thresholds, splits, cost table, imported Stage 3AQ contract pinning, canonical config hash, `EvaluationConfig` validation, manifest commit constants |
| `data.py` | Split authorization, calendar range/candle guards, malformed-data validation, metadata/hash-only dataset inspection, future explicit-period loader |
| `execution.py` | Typed adapter around frozen Stage 3AQ `entry_signal`/`run_backtest` and scenario verification |
| `metrics.py` | Independent ledger replay, gap-stop classification, daily curves/returns, drawdown, exposure, risk limits, bootstrap CIs, trade statistics, folds, benchmarks, regime reports |
| `gates.py` | Machine-readable G1–G14 gate construction, statuses, and decision precedence |
| `harness.py` | End-to-end `evaluate_candles`, explicit-period entry points, development+validation combination, reproducibility manifest |
| `__init__.py` | Public research-only exports |

The harness is absent from `default_registry` and has no production, DEMO, or
LIVE call sites.

## 3. Frozen configuration

Canonical evaluation configuration hash:
`7da3ab21ddb0454fd601d7af19b987db640fc0746cf33c8e38f7ac732b465510`.

| Setting | Frozen value |
|---|---|
| Initial equity | 1000 |
| Primary cost scenario | `base` (non-base override rejected by `evaluate_candles`) |
| Bootstrap resamples | 10,000 |
| Bootstrap seed | 20240101 |
| Confidence level | 0.95 two-sided |
| Portfolio block length | 28 days primary; 14/28/56 sensitivity |
| Sample admissibility floors | total < 40 or validation < 15 => INCONCLUSIVE |
| Sample PASS floors | total >= 60, validation >= 20, entry quarters >= 8 |
| G3 gross expectancy | >= 96 bp |
| G4 gross lower 95% CI | > 50 bp |
| G7 max drawdown | <= 0.40 |
| G11 top-1 gross-win share | <= 0.50 |
| G12 stability | 4 sequential folds, >= 2 non-negative, max fold share <= 0.75 |
| Workers | 1 |
| RAM target / hard cap | 4 GB / 6 GB |
| Historical evaluation enabled | false |
| Test-period authorization enabled | false |

### Cost scenarios

| Scenario | Fee | Half-spread | Slippage | Impact | Round trip |
|---|---:|---:|---:|---:|---:|
| optimistic | 13 bp | 2 bp | 2 bp | 0 bp | 34 bp |
| base | 13 bp | 5 bp | 5 bp | 2 bp | 50 bp |
| conservative | 13 bp | 15 bp | 15 bp | 5 bp | 96 bp |

The harness imports the Stage 3AQ `CostScenario` objects and revalidates all
components at import and execution time. Costs cannot be lowered.

## 4. Data authorization and validation order

1. `assert_period_authorized` rejects `quarantine`, `test_untouched`, and any
   unknown/all-period label before any file access.
2. `run_authorized_evaluation(*, period=...)` is keyword-only and has no default
   period. Forbidden periods are rejected before calling the loader. There is no
   all-period helper and no caller flag can authorize forbidden data.
3. `load_authorized_candles` verifies the pinned path and SHA-256 before parsing
   the dataset, selects only rows inside the named authorized split, enforces
   exact bar counts/boundaries, and validates the closed/contiguous OHLC
   contract. It is not called anywhere in Stage 3AS.
4. `evaluate_candles` validates labels and timestamp coverage against forbidden
   calendar ranges, then runs the frozen candidate validator before any
   execution.
5. `assert_candles_authorized` rejects any candle span overlapping a forbidden
   range regardless of the supplied label.

## 5. Evaluation flow

For one accepted candle sequence:

1. Validate configuration, candidate contract, candles, exact authorized split
   boundaries (when applicable), and the frozen primary cost scenario.
2. Run the frozen Stage 3AQ candidate for optimistic, base, and conservative
   scenarios with initial equity 1000.
3. Independently replay each scenario ledger, verifying fills, adverse costs,
   fees, cost components, timestamps, sequential positions, minimum notional,
   risk sizing, equity-curve cash/position marks, final cash, PnL sum, and
   final-equity identity.
4. Use the **base** scenario for primary trade statistics, daily equity curve,
   maximum drawdown, portfolio and cluster bootstrap CIs, concentration, folds,
   regime reports, and benchmarks. All three scenarios are used for cost
   monotonicity (G13) and G6.
5. Build the G1–G14 gate table and decision, then emit a machine-readable
   artifact with configuration, period metadata, candidate ledger, audits,
   statistics, benchmarks, regime reports, and gate reasons.

## 6. Metric operationalization

- **Gross expectancy (bp):** mean of `gross_pnl / entry_notional * 10000` per
  trade, with episode-clustered bootstrap CI (cluster = calendar quarter of
  entry).
- **Net expectancy (R):** mean of `net_pnl / planned_risk_amount`, with the
  same quarter-clustered bootstrap CI.
- **Portfolio bootstrap:** daily UTC equity points (last 4h mark of each day),
  simple day-over-day returns, stationary block bootstrap of the mean with
  geometric block lengths truncated at 3x mean block length.
- **Confidence intervals:** two-sided 95% percentile intervals over 10,000
  deterministic resamples with seed 20240101. Too-few observations return
  `null` bounds rather than fabricated precision.
- **Max drawdown:** largest peak-to-trough fraction of the base mark-to-market
  equity curve, including initial equity and end-of-data liquidation.
- **Concentration:** top-1 and top-3 positive gross-win dollars divided by total
  gross winning dollars; ex-top-3 positive gross-win share and ex-top-3 net PnL
  are reported.
- **Folds:** four equal sequential bar-index folds; trades assigned by exit bar
  index; stability requires total net > 0, at least two non-negative folds, and
  maximum fold net-PnL share <= 0.75.
- **Risk limits (G8):** entry notional <= 50% of signal equity, cash-funded
  entry (no leverage), planned/initial/effective risk <= 1%, sequential
  non-overlapping positions, and long-only candidate contract.
- **Benchmarks (G9):** cash 0%; full BTC buy-and-hold net of base costs; and
  `buy_and_hold_risk_matched` (alias `buy_and_hold_exposure_matched`). The
  exposure-matched benchmark follows the Stage 3AM operationalization:
  bar-weighted deployed entry notional divided by `(initial_equity * bars
  processed)`, capped at 100%, held from first open to final close with the
  same adverse buy/sell and fee model.
- **Gap-through stops:** stop-loss exits with
  `exit_reference_price < initial_stop_trigger`; normal stops are the remainder.
  Count, net PnL, loss beyond initial risk, mean and worst realized R are
  reported without hiding gap risk.
- **Regime report (descriptive, no gate):** calendar half-year buckets by entry
  time; at the signal bar, trend context uses
  `(SMA200[t] - SMA200[t-30]) / SMA200[t] >= 0.01` (`strong_uptrend`, else
  `mild_uptrend`), and volatility context uses `ATR20[t] / close[t] >= 0.01`
  (`high_volatility`, else `lower_volatility`).

## 7. Gate table and decision precedence

Every gate exposes `gate_id`, `description`, `required_threshold`,
`observed_value`, `status` (`PASS`/`FAIL`/`INCONCLUSIVE`), and `explanation`.

| Gate | Requirement |
|---|---|
| G1 | Data integrity and no-lookahead audit pass |
| G2 | >=60 total dev+val trades, >=20 validation trades, >=8 entry quarters; below floors => INCONCLUSIVE |
| G3 | Gross expectancy point estimate >= 96 bp |
| G4 | Gross expectancy lower 95% CI > 50 bp |
| G5 | Base net expectancy > 0 and lower 95% CI > 0 |
| G6 | Net return > 0 at base and conservative costs |
| G7 | Max drawdown <= 40% |
| G8 | Exposure/risk/position/direction/leverage limits |
| G9 | Beat cash and exposure-matched BTC buy-and-hold net of costs |
| G10 | Block and episode-clustered bootstrap agree on sign and significance; disagreement => INCONCLUSIVE |
| G11 | No single trade > 50% of gross winning dollars; top-3/ex-top-3 reported |
| G12 | >=2 of 4 folds non-negative and no fold > 75% total net P&L |
| G13 | Net return non-increasing optimistic >= base >= conservative |
| G14 | Independent audit reproduces accounting, fill, fee, and metric identities |

Decision precedence:

1. G1 FAIL or G14 FAIL => `FAIL`.
2. G2 not PASS => `INCONCLUSIVE` (insufficient sample can never be `PASS`).
3. Any gate FAIL => `FAIL`.
4. Any gate INCONCLUSIVE => `INCONCLUSIVE`.
5. All G1–G14 PASS => `PASS`.

## 8. Development + validation combination

`combine_period_results` accepts exactly one `development` artifact and one
`validation` artifact with matching preregistration/config hashes and an exact
non-overlapping chronological boundary. It:

- offsets validation bar indices by development bar count and reassigns
  sequential trade IDs;
- scales validation monetary fields by
  `development_final_equity / initial_equity` so pooled statistics share one
  capital base, while prices, quantities, realized R, and risk ratios remain
  unchanged and source ledgers remain authoritative;
- chains daily equity curves, benchmarks, and scenario returns;
- retains source-period regime context reports and builds combined half-year
  buckets;
- populates G2 with total dev+val trades, validation trade count, and entry
  quarters, then recomputes G1–G14 and the decision.

## 9. Reproducibility and freeze artifacts

`reproducibility_manifest` and `docs/research/stage3as/harness_manifest.json`
record the frozen preregistration hash, Stage 3AQ/3AR source commits, all
Stage 3AS source/test hashes, evaluation configuration hash, dataset
identity/fingerprint metadata without OHLCV row loading, commands/results,
runtime limits, and explicit confirmation that no historical performance
evaluation occurred.
