# Stage 3AV Full Harness Regression Audit

## Result

**PASS for full harness economic/accounting/temporal regression on synthetic
data**, subject to the separate Finding A/B residual issues documented in the
remediation audit. No regression defect was found in the frozen strategy
implementation, execution/accounting engine, statistical calculations, gates,
or period isolation.

## Independent method

The audit built deterministic synthetic 4-hour BTCUSDT-shaped candles (not
historical rows) and computed expected values directly from the frozen Stage
3AP/3AS rules, using independent Decimal arithmetic and independent reference
implementations for statistical procedures. Expected values were not copied
from harness-generated outputs.

Synthetic target fixture: 253 candles with a pullback/stabilization entry
signal at bar 241 and next-bar open entry at bar 242, target exit at bar 250.

## Areas verified and exact expected values

### Strategy signal and lookahead/next-open execution

- Independent SMA200 (`sma200`), lagged SMA200 (`sma200_lag`), ATR20, and
  30-bar prior high matched signal fields exactly.
- Signal timestamp is the signal bar close time; entry is next bar open
  (bar 242), with entry reference `131.200000` at that bar's open.
- Entry signal at bar 240 is `None`; changing all bars from bar 251 onward did
  not change the completed trade at bar 250, establishing no future lookahead.
- Evaluating a prefix through bar 250 reproduced the same trade and matching
  mark-to-market prefix.

### Cost scenarios, fills, sizing, fees, and accounting

Independent calculations for all three frozen round-trip cost scenarios
optimistic 34 bp, base 50 bp, conservative 96 bp:

| Scenario | Expected net PnL | Expected final equity |
| --- | ---: | ---: |
| optimistic | `22.528932` | `1022.528932` |
| base | `21.692515` | `1021.692515` |
| conservative | `17.543701` | `1017.543701` |

Base target trade exact reconciliation:

- entry price `131.958160`
- initial stop trigger `129.503160`
- initial stop fill `129.347756`
- quantity `3.789079`
- entry notional `500.000000` (reported), entry fee `0.650000`
- target exit bar 250 reference `138.034160`, exit fee `0.679929`
- gross PnL `24.250106`, realized R `2.169252`
- holding bars 8

Entry notional plus entry fee did not exceed 1000 USDT cash; exposure cap
roughly 50% and planned risk cap 1% (10 USDT) were independently checked.
Ledger audit `ok=true`, reconciliation residual `0.000000`, and all scenario
summaries reconciled. Cost sensitivity was monotonic non-increasing across
optimistic → base → conservative.

### Stop/target precedence, gap fills, time exit, end-of-data liquidation

- Gap-through stop fixture: bar 243 opens `128`, high `138.5`, low `127`, close
  `138`. Stop triggered at bar 243 with exit reference `128.000000`, exit reason
  `stop_loss`, gap-through stop count 1, normal stop count 0; net PnL matched
  independent calculation.
- Same-bar stop-and-target fixture (bar 243 low 129 breaches stop while high
  138.5 exceeds target): stop precedence produced `stop_loss` at bar 243 with
  expected stop fill and net PnL.
- Time-exit fixture: 303-bar extension produced `time_exit` at bar 303 with
  holding bars 61 and exit timestamp at bar 303 open.
- End-of-data liquidation on a 244-bar prefix: `end_of_data_liquidation` at bar
  243 close reference `132.500000`, exact independent final equity and ledger
  reconciliation.

### Drawdown, returns, exposure, benchmarks, concentration, folds, bootstraps

- Independently rebuilt daily equity series and daily returns; matched harness
  `daily_equity_curve` exactly, including number of daily returns.
- Recomputed max drawdown and average exposure fraction from the
  mark-to-market curve; matched reported `statistics`.
- Independently replayed buy-and-hold fills/fees/final equity for all three cost
  scenarios; matched benchmark reports.
- Independent four-trade statistics fixture verified trade count, entry quarter
  derivation (3 quarters `2021-Q1/Q2/Q3`), gross/net expectancy, total fees
  and costs, gross win totals, top-1/top-3/ex-top-3 concentration, net PnL, and
  win rate.
- Independent fold fixture verified 4-fold boundaries `[0,25,50,75,100]`, fold
  PnL shares `[0.5,0.25,0.125,0.125]`, stability PASS, and concentration
  failure for a 100% single-fold share.
- Independent stationary-block and cluster bootstraps with 250 resamples and
  seed 20240101 matched exactly; portfolio bootstraps matched independent
  14/28/56-day sensitivity and 28-day primary with 10,000 resamples, seed
  20240101.

### Gates, decision precedence, period isolation, determinism

- Verified all 14 gate IDs and threshold edges:
  - G2 PASS at 60/20/8, INCONCLUSIVE below admissibility or PASS floors
  - G3 PASS at 96 bp, FAIL at 95.999999 bp
  - G4 FAIL at 50.0 bp and PASS above
  - G5 FAIL at non-positive net expectancy/CI low
  - G6 FAIL at non-positive conservative return
  - G7 PASS at 0.40 max drawdown, FAIL at 0.400001
  - G8 FAIL when risk limits fail
  - G9 FAIL when candidate return does not exceed exposure-matched return
  - G10 INCONCLUSIVE for negative CI low
  - G11 PASS at 0.50 top-1 share, FAIL at 0.500001
  - G12 FAIL when stability fails
  - G13 FAIL when cost monotonicity fails
  - G14 FAIL when accounting/timing integrity fails
- Overall precedence verified: all-pass → PASS; sample floor miss →
  INCONCLUSIVE; max drawdown violation → FAIL; accounting/timing failure →
  FAIL.
- Period authorization verified for authorized/frozen ranges, forbidden
  overlaps, non-UTC datetimes, reversed ranges, forbidden candle coverage,
  wrong split coverage, malformed OHLCV, and gaps.
- Repeated evaluation with same synthetic input was byte-for-byte
  deterministic; direct Stage 3AQ `run_backtest` was deterministic across cost
  scenarios and reconciled through `ledger_integrity`.
- Full combined test suite passed identically under `PYTHONHASHSEED=0`, `1`,
  and `999`.

## Test execution evidence

Combined single-worker run of Stage 3AS/3AT/3AU/3AQ/3AR/3AV and protected
Stage 3AL/3AM suites:

```bash
PYTHONPATH=. PYTHONHASHSEED=0 .venv/bin/pytest -q -o addopts='' -p no:xdist \
  backend/tests/test_stage3as_harness.py \
  backend/tests/test_stage3at_independent_audit.py \
  backend/tests/test_stage3au_remediation.py \
  backend/tests/test_stage3aq_trend_pullback_continuation.py \
  backend/tests/test_stage3ar_independent_audit.py \
  backend/tests/test_stage3av_independent_audit.py \
  backend/tests/test_stage3al_btcusdt_4h_donchian_55_20.py \
  backend/tests/test_stage3am_harness_audit.py
```

Result for each seed (0, 1, 999): **299 passed, 5 strict xfailed**.

Static checks:

```bash
.venv/bin/ruff check backend/app/services/backtest/stage3as \
  backend/tests/test_stage3as_harness.py \
  backend/tests/test_stage3at_independent_audit.py \
  backend/tests/test_stage3au_remediation.py \
  backend/tests/test_stage3av_independent_audit.py
.venv/bin/ruff format --check backend/app/services/backtest/stage3as \
  backend/tests/test_stage3as_harness.py \
  backend/tests/test_stage3at_independent_audit.py \
  backend/tests/test_stage3au_remediation.py \
  backend/tests/test_stage3av_independent_audit.py
.venv/bin/mypy backend/app/services/backtest/stage3as
```

Results: Ruff all checks passed; 11 files formatted; mypy success in 7 source
files.

## Data-access and safety record

- Historical OHLCV rows accessed for evaluation: **0**
- Historical candidate evaluations: **0**
- Historical trade counts/performance calculated: **none**
- Quarantine accessed: **false**
- Untouched-test accessed: **false**
- Development/validation historical backtests: **none**
- Docker/dataset/database/service/DEMO/LIVE/production modification: **none**
- Workers: **1**
