# Stage 3AS — Harness Implementation Report

**Status:** IMPLEMENTATION COMPLETE — HARNESS FROZEN  
**Date:** 2026-12-20  
**Stage:** 3AS (isolated strategy-specific evaluation harness only)  
**Candidate:** `btcusdt_4h_trend_pullback_continuation_v1` v1.0.0  
**Implementation commit:** `7b146bd7bf372db2dcf84ae08aba44cd9238e736`  
**Base commit:** `b08516d5bfee9591f65fa395e4553abc65f514dc` (Stage 3AR audit packet)  
**Decision:** `PASS — HARNESS FROZEN; READY FOR INDEPENDENT HARNESS AUDIT`

No historical performance evaluation, optimization, DEMO registration, LIVE
trading, dataset mutation, Docker build, or dependency change was performed.

## 1. Preconditions verified

| Check | Result |
|---|---|
| Branch | `main` |
| HEAD at start | `b08516d5bfee9591f65fa395e4553abc65f514dc` |
| `origin/main` at start | `b08516d5bfee9591f65fa395e4553abc65f514dc` |
| Working tree before Stage 3AS | clean |
| Frozen Stage 3AP preregistration SHA-256 | `a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484` |
| Stage 3AQ candidate SHA-256 | `6f3635715b4f65362b3019dcd0d22b3d237c121fb8777825eac714b08b40c8a6` |
| Stage 3AR audit SHA-256 | `5b7e4fbeae5ab420dbc5fbb7e9b589c0a30adf1462dd604602e0cea45189343a` |

## 2. New isolated artifacts

Only Stage 3AS code, tests, and documentation were added.

| Artifact | Lines | SHA-256 |
|---|---:|---|
| `backend/app/services/backtest/stage3as/__init__.py` | 100 | `76ffc55200c760d5575e7044e374afffdb8c72d5c360d8ffd5de62cbb2cb33a6` |
| `backend/app/services/backtest/stage3as/config.py` | 244 | `4c4ad53cdd0f8d8130b438c36a7c3f176835259f8c563b4990d434eacaaaf6ba` |
| `backend/app/services/backtest/stage3as/data.py` | 249 | `4126086534e68e243f39b71ba63ff90d6f410dd3ee46d12d7373abd29e7f9382` |
| `backend/app/services/backtest/stage3as/execution.py` | 117 | `6d7310fab12096f331d3bb341538f0bddd7e3590591855554c01a59c89d72d4a` |
| `backend/app/services/backtest/stage3as/gates.py` | 550 | `b8c7b21af36b9f931adb6cdf00369ad16b999280d4575bff9eb484b964de15b6` |
| `backend/app/services/backtest/stage3as/harness.py` | 821 | `db7a7db5042f8a42d5fe3dbf8d4390355e1ecf646138b3fed982ca87c9a6fe63` |
| `backend/app/services/backtest/stage3as/metrics.py` | 935 | `1f906839bd3bc2196139423aedf21574fb6fbe448ea61f79bf67679f5e9286a7` |
| `backend/tests/test_stage3as_harness.py` | 1476 | `b7a381b5b1070a02f983c440a0afde7a4d84c2dcb40a57508f853699fe70111e` |

Evaluation configuration hash:
`7da3ab21ddb0454fd601d7af19b987db640fc0746cf33c8e38f7ac732b465510`.

## 3. Implementation summary

### 3.1 Frozen authority and candidate consumption

`config.py` imports the Stage 3AQ strategy identity, version, preregistration
hash, and cost scenarios, then asserts at import time that the exact Stage 3AP
component mapping is preserved: optimistic 34 bp, base 50 bp, conservative
96 bp round trip. `EvaluationConfig.validate` rejects any threshold relaxation,
non-single-worker setting, RAM ceiling violation, or attempt to enable
historical/test-period authorization.

`execution.py` wraps the frozen Stage 3AQ `entry_signal` and `run_backtest`
through typed adapter boundaries. Stage 3AS does not duplicate signal,
sizing, stop, target, exit, or cost logic and does not change Stage 3AQ
behavior.

### 3.2 Authorization and data boundary

`data.py` defines the authorized splits (development, validation) and forbidden
splits (quarantine, untouched test). Forbidden or unknown period labels and
calendar ranges are rejected before dataset file access. `evaluate_candles`
also validates candle dates against forbidden windows, preventing a mislabeled
synthetic call from smuggling forbidden dates. `dataset_metadata` performs only
file size/SHA-256 and dataset-manifest metadata reads; it never parses OHLCV
rows.

### 3.3 Execution, ledger audit, and metrics

`harness.evaluate_candles` validates inputs, rejects non-base primary cost
overrides, runs all three cost scenarios, and independently audits every
scenario ledger. `metrics.py` implements:

- fill, fee, cost-component, timestamp, position sequencing, equity curve,
  cash, PnL sum, and final-equity identity replay;
- gap-through-stop classification and loss-beyond-initial-risk reporting;
- daily UTC equity points and simple daily returns;
- max drawdown, exposure metrics, and risk-limit checks;
- stationary block bootstrap and calendar-quarter cluster bootstrap CIs with
  10,000 resamples and seed 20240101;
- trade statistics, top-1/top-3/ex-top-3 concentration, and four-fold stability;
- cash, full buy-and-hold, and exposure-matched buy-and-hold benchmarks;
- descriptive calendar half-year and trend/volatility regime reports with no
  gate dependence.

### 3.4 Gates and combination

`gates.py` emits all G1–G14 gates with the exact six required machine-readable
fields and implements the frozen decision precedence: critical integrity
failure => FAIL; G2 below sample floor => INCONCLUSIVE (never PASS); otherwise
any FAIL => FAIL; then any INCONCLUSIVE => INCONCLUSIVE; all PASS => PASS.

`combine_period_results` joins exact development and validation artifacts,
offsets validation bar indices, scales validation monetary fields to the
combined capital base while preserving ratios and source ledgers, chains
equity curves/benchmarks/cost returns, and recomputes G2 and the full decision.

## 4. Verification commands and results

All commands ran single-worker (`-p no:xdist`, no parallel plugin). Results at
implementation commit:

| Command | Result |
|---|---|
| `.venv/bin/pytest -q -o addopts='' -p no:xdist backend/tests/test_stage3as_harness.py backend/tests/test_stage3aq_trend_pullback_continuation.py backend/tests/test_stage3ar_independent_audit.py` | `132 passed in 6.48s` |
| `PYTHONPATH=. .venv/bin/pytest -q -o addopts='' -p no:xdist backend/tests/test_stage3al_btcusdt_4h_donchian_55_20.py backend/tests/test_stage3am_harness_audit.py` | `61 passed in 3.00s` |
| `PYTHONHASHSEED=1 .venv/bin/pytest -q -o addopts='' -p no:xdist backend/tests/test_stage3as_harness.py` | `68 passed in 5.78s` |
| `PYTHONHASHSEED=999 .venv/bin/pytest -q -o addopts='' -p no:xdist backend/tests/test_stage3as_harness.py` | `68 passed in 5.40s` |
| `.venv/bin/ruff check backend/app/services/backtest/stage3as backend/tests/test_stage3as_harness.py` | `All checks passed!` |
| `.venv/bin/ruff format --check backend/app/services/backtest/stage3as backend/tests/test_stage3as_harness.py` | `8 files already formatted` |
| `.venv/bin/mypy backend/app/services/backtest/stage3as` | `Success: no issues found in 7 source files` |

Environment: Python 3.13.14, pytest 8.3.4, ruff 0.9.6, mypy 1.15.0.

Single-worker resource measurement for the 132-test combined run: elapsed
7.36 s, maximum RSS 78,688 KiB (~77 MiB), far below the 4 GB target and 6 GB
hard cap.

## 5. Protected artifacts

A diff from base `b08516d5bfee9591f65fa395e4553abc65f514dc` to implementation
commit `7b146bd7bf372db2dcf84ae08aba44cd9238e736` over the frozen Stage 3AP,
Stage 3AL, Stage 3AM, Stage 3AQ, Stage 3AR artifacts, their tests, and
`backend/data/datasets` returned no paths. Existing data, database, DEMO, LIVE,
and production strategy registry state were not modified.

## 6. Dataset identity (metadata/hash only)

| Field | Value |
|---|---|
| Path | `backend/data/datasets/BTCUSDT-4h-20210101-20260901.json` |
| Size | 5,455,039 bytes |
| Actual SHA-256 | `35455c60128b536cfb44bdad0228655659aee0a916deda4f0a3eb30ccc24d0aa` |
| Expected SHA-256 | `35455c60128b536cfb44bdad0228655659aee0a916deda4f0a3eb30ccc24d0aa` |
| Expected fingerprint | `eceb7971a62d7101` |
| Manifest bars / gaps | 12,414 / 0 |
| OHLCV rows loaded | false |

## 7. Explicit confirmation

Stage 3AS performed **zero** historical performance evaluations. No historical
OHLCV row was loaded, inspected, or evaluated; no quarantine or untouched-test
period was accessed; no historical return, drawdown, win rate, gate outcome, or
other performance claim was produced. The only candidate executions were over
deterministic synthetic fixtures in the test suite and design validation.
Stage 3AT has not been started, and historical evaluation remains unauthorized.
