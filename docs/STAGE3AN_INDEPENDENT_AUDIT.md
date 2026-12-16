# Stage 3AN — Independent Audit

**Stage:** 3AN — Independent audit of the development/validation evaluation  
**Date:** 2026-12-16  
**Scope:** Frozen Stage 3AL candidate, frozen Stage 3AM harness, authorized
development/validation evaluation artifacts, and reproducibility.  
**Quarantine/untouched test evaluated:** NO

## 1. Audit objective and independence

The audit re-derived the Stage 3AN results from the frozen candidate and frozen
harness rather than trusting summary documents. It checked:

1. frozen source/dataset hashes and commits;
2. that no frozen artifact changed during evaluation;
3. that only development and validation periods were loaded or evaluated;
4. that costs are applied once per leg and the trade ledger reconciles;
5. that two independent full runs are deterministic;
6. that all G1–G14 gate fields and decisions follow the frozen protocol;
7. that no production/DEMO/LIVE state or Docker volume was modified.

The evaluation runner (`backend/scripts/run_stage3an_evaluation.py`) is a new
research-only script. It imports the frozen candidate/harness, does not modify
them, and writes results under `docs/research/stage3an/`.

## 2. Frozen-state and boundary verification

| Check | Result | Evidence |
|---|---|---|
| Branch/HEAD at start | PASS | `main` at `b832c1a`, clean, synced to `origin/main` |
| Stage 3AL commits present | PASS | `6df5c79`, `8e78904` |
| Stage 3AM freeze commits present | PASS | `56dcc3d`, `b832c1a` |
| Candidate module hash | PASS | `b9d67969...109e6` |
| Harness module hash | PASS | `237a3297...1276` |
| Harness test hash | PASS | `69fa0f32...49b7` |
| Harness config hash | PASS | `db1fab74...410c` |
| Spec v1.0.0 / amendment JSON hashes | PASS | `258a569d...c6cc` / `0d345f1c...fced` |
| Dataset SHA-256 / fingerprint | PASS | `35455c60...d0aa` / `eceb7971a62d7101` |
| Candidate absent from production registry | PASS | import check + frozen tests |
| Only dev/val evaluated | PASS | runner asserts period in `{development, validation}`; harness guard rejects forbidden periods before load |
| Quarantine/test never loaded | PASS | no such labels/ranges constructed in runner; `test_period_touched=False` on all trades |
| Frozen artifacts unmodified | PASS | hashes re-checked; git diff touches only research script/output/docs |

## 3. Integrity and accounting audit

- **Metric reproduction:** all performance, trading, cost, statistical, and
  benchmark figures in the report were read from the generated JSON artifacts,
  which are produced directly by the frozen harness plus transparent derivations.
- **Deterministic re-run:** two complete independent evaluations produced
  identical trade-ledger SHA-256 hashes and identical deterministic metrics
  (`reproducibility_check.deterministic_rerun_identical = true`).
- **Cost application:** each round trip records entry/exit fills, explicit fees,
  and adverse price concession reconstructed by the frozen harness. No cost is
  applied twice. Combined adverse cost is decomposed into spread/slippage/impact
  shares by configured basis-point proportions; the shares sum exactly to the
  total adverse concession.
- **Ledger reconciliation:** `final_equity = initial_equity + Σ net_pnl` and
  `gross_before_costs − total_cost = net_pnl` hold for all six period/scenario
  combinations within the frozen 6-decimal per-trade quantization tolerance.
  Development-optimistic has a `-0.000003 USDT` residual over 32 trades
  (3 × 10⁻⁶); all other combinations are within 10⁻⁶. This is quantization
  rounding, not an accounting defect.
- **Trade records:** every scenario artifact includes the full trade ledger
  (32/34 development trades, 13 validation trades per scenario) with entry/exit
  timing, fills, size, notional, risk, stop, cap binding, fees, adverse costs,
  and net PnL.
- **No lookahead:** frozen harness synthetic future-mutation/closed-bar tests
  pass; the evaluation uses only authorized closed bars and the frozen signal,
  stop, and next-open execution logic unchanged.
- **Benchmarks:** cash, full B&H, and exposure-matched B&H are computed by the
  frozen harness on the same candles and same cost scenario.

## 4. Findings

### 4.1 No frozen-artifact modification found

The candidate and harness source hashes match the Stage 3AM freeze record
exactly. No parameter, rule, cost, or statistical setting was changed.

### 4.2 Open finding — harness G8 `risk_limits_ok` compares to initial equity

The frozen harness helper `_risk_limits_ok()` checks
`trade.notional <= 0.50 * config.initial_equity`, using **initial** equity
(1000 USDT) rather than the equity at the signal bar. The candidate's frozen
v1.0.1 sizing applies the 50% cap to **equity at signal close**.

Consequences in validation (equity grew above 1000):
- harness reports `risk_limits_ok = false` because 6 trades have notional
  548–597 USDT (> 500 USDT);
- the trade ledger shows those trades are 47.5%–50.0% of equity at signal
  (`max notional / equity_at_signal = 0.49999813`), and effective risk at entry
  never exceeds 0.9988% (target 1%);
- development never exceeds initial equity, so the check is `true` there.

This is a harness gate-interpretation discrepancy, not a candidate violation.
Per Stage 3AN instructions the frozen harness was **not modified**. This finding
remains open and is recorded as a corrective item for any future harness
revision. It is not needed to reject the candidate: development already fails
G3, G4, G5, G6, G9, and G12 independently.

### 4.3 Classification of per-period decisions

Frozen `evaluate_candles()` sets `dev_val_trade_count = null` for a single-period
call, so `decision_from_metrics()` returns `INCONCLUSIVE` on every raw
period/scenario artifact. Applying the frozen gate mapping with the combined
`dev_val_trade_count` (and period trade count) gives:

- **Development:** `FAIL` — trade count 32 passes G2, but G3, G4, G5, G6, G9,
  G12 fail; G8/G10/G11/G13/G14 otherwise clean (G8 on ledger).
- **Validation:** `INCONCLUSIVE` — 13 trades < 15 (G2); G3–G7, G9, G11–G13 pass
  at point-estimate level (G8 ledger-compliant, harness check open); at
  conservative cost G10 block/cluster disagree; top-3 concentration is 79.4%.

### 4.4 Statistical audit

The confidence intervals reported are the preregistered cluster and block
bootstrap intervals (seed `20240101`, 10,000 resamples). Audit notes:

- validation has only 4 calendar-quarter clusters and 13 trades; percentile
  cluster-bootstrap intervals with so few clusters are not reliable enough to
  support a pass;
- top-3 gross winners account for 79.4% of validation gross winning PnL;
- development and validation have opposite signs; pooling is not justified;
- extremely low exposure (6.2% dev, 15.1% validation) means portfolio Sharpe and
  CAGR reflect a mostly-cash account and must be interpreted with the
  exposure-matched benchmark.

## 5. Gate audit summary

| Gate | Development | Validation |
|---|---|---|
| G1 data/no-lookahead | PASS | PASS |
| G2 sample size | PASS (32 >= 15; dev+val 45 >= 25) | INCONCLUSIVE (13 < 15) |
| G3 gross >= 96 bp | FAIL (-32.83 bp) | point PASS (+496.40 bp) |
| G4 gross CI low > 50 bp | FAIL (-227.00 bp) | point PASS (+86.39 bp) |
| G5 net expectancy > 0 & CI low > 0 | FAIL | point PASS |
| G6 positive net base & conservative | FAIL | point PASS |
| G7 drawdown <= 40% | PASS | PASS |
| G8 risk limits | PASS (ledger & harness) | harness flag OPEN; ledger PASS |
| G9 beats cash & matched B&H | FAIL | point PASS (base) |
| G10 block/cluster agree | PASS | base/opt PASS; conservative INCONCLUSIVE |
| G11 concentration <= 50% | PASS (39.41%) | PASS (41.88%) |
| G12 stability | FAIL (1/4 folds) | point PASS (3/4) |
| G13 cost monotonicity | PASS | PASS |
| G14 independent audit | PASS with rounding note | OPEN G8 harness finding; otherwise PASS |

## 6. Safety and resource audit

- Single worker; RAM target 4 GB/hard 6 GB configured in frozen harness.
- No Docker build/rebuild or `docker compose down -v`.
- No datasets, database records, backups, or volumes deleted.
- No DEMO bot, position, order, or portfolio modified.
- Candidate not registered in production; LIVE not enabled.
- Quarantine and untouched test periods untouched.

## 7. Audit verdict

The evaluation faithfully executed the frozen candidate with the frozen harness
on the authorized development and validation periods, and its deterministic
metrics and ledgers reproduce. The candidate fails development economic gates
and validation lacks sufficient independent trades/stability; the G8 harness
check discrepancy is documented and left unfixed.

**Final classification: REJECT CANDIDATE.**
