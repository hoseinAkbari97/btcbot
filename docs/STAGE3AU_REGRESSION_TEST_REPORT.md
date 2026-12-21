# Stage 3AU Regression Test Report

## Environment

- Single worker (`-p no:xdist`, no parallel workers).
- No Docker build.
- No database or persistent-volume access.
- Synthetic fixtures and temporary synthetic files only.
- Python 3.13.14, pytest 8.3.4, ruff 0.9.6, mypy 1.15.0.

## New regression suite

`backend/tests/test_stage3au_remediation.py` — 28 tests covering all three
Stage 3AT findings with independently constructed expected values.

Structure:

- Finding A configuration integrity: 8 tests.
- Finding B sample-size integrity: 8 tests (including parametrized floor
  cases).
- Finding C forbidden-data parsing: 7 tests.
- Shared synthetic fixture setup is synthetic-only; no expected gate value is
  computed by the implementation under test.

The Stage 3AT audit tests were promoted from strict xfail findings to direct
assertions of remediated behavior. The Stage 3AT historical documents under
`docs/research/stage3at/` are unchanged.

## Test execution results

### Core remediation and related suites

Command:

```bash
.venv/bin/pytest -q -o addopts='' -p no:xdist \
  backend/tests/test_stage3as_harness.py \
  backend/tests/test_stage3at_independent_audit.py \
  backend/tests/test_stage3au_remediation.py \
  backend/tests/test_stage3aq_trend_pullback_continuation.py \
  backend/tests/test_stage3ar_independent_audit.py
```

Result: **185 passed**

### Additional frozen-harness regression suites

Command:

```bash
PYTHONPATH=. .venv/bin/pytest -q -o addopts='' -p no:xdist \
  backend/tests/test_stage3al_btcusdt_4h_donchian_55_20.py \
  backend/tests/test_stage3am_harness_audit.py
```

Result: **61 passed**

### Determinism checks

```bash
PYTHONHASHSEED=1 .venv/bin/pytest -q -o addopts='' -p no:xdist \
  backend/tests/test_stage3as_harness.py
```

Result: **68 passed**

```bash
PYTHONHASHSEED=999 .venv/bin/pytest -q -o addopts='' -p no:xdist \
  backend/tests/test_stage3au_remediation.py
```

Result: **28 passed**

### Static checks

```bash
.venv/bin/ruff check backend/app/services/backtest/stage3as \
  backend/tests/test_stage3as_harness.py \
  backend/tests/test_stage3at_independent_audit.py \
  backend/tests/test_stage3au_remediation.py
.venv/bin/ruff format --check backend/app/services/backtest/stage3as \
  backend/tests/test_stage3as_harness.py \
  backend/tests/test_stage3at_independent_audit.py \
  backend/tests/test_stage3au_remediation.py
.venv/bin/mypy backend/app/services/backtest/stage3as
```

Results:

- Ruff check: **All checks passed!**
- Ruff format check: **10 files already formatted**
- Mypy: **Success: no issues found in 7 source files**

## Coverage against Stage 3AT findings

### Finding A

- Modified initial equity rejected.
- Modified default cost scenario rejected.
- Modified configuration hash rejected.
- Nested configuration mutation rejected.
- Supply to public evaluation API rejected.
- Invalid configuration rejected before historical row/file/hash access.
- Lower-level public gate/metric helpers reject modified configuration.
- Three reporting scenarios preserved.

Regression tests: 8 in Stage 3AU suite plus promoted Stage 3AT finding tests.

### Finding B

- One actual trade cannot pass the 60-trade G2 floor.
- One validation trade cannot pass the 20-trade validation floor.
- Seven distinct entry quarters cannot pass the 8-quarter floor.
- Supplied fake counts/metadata are ignored or rejected.
- Duplicate trade rows cannot inflate counts.
- Rejected orders and empty artifacts do not count as completed trades.
- Entry-quarter count derived from actual entry timestamps.
- Exact PASS boundary (60/20/8) verified to produce G2 PASS; every tested
  below-floor variant produces INCONCLUSIVE.
- Public sample-size override raises `TypeError`.

Regression tests: 8 in Stage 3AU suite (one parametrized across 6 floor cases)
plus promoted Stage 3AT finding test.

### Finding C

- Forbidden OHLCV values never parsed.
- Mixed-period input safe.
- Malformed forbidden OHLCV payloads skipped without inspection.
- Authorized malformed OHLCV data fails validation.
- Timestamp boundaries inclusive/exclusive correct.
- Malformed timestamps fail safely.
- No forbidden candle reaches output.

Regression tests: 7 in Stage 3AU suite plus promoted Stage 3AT finding test.

## Data-access and safety record

- Historical OHLCV rows accessed for evaluation: **0**
- Historical candidate evaluations performed: **0**
- Historical backtests / metrics / optimizations run: **none**
- Quarantine accessed: **false**
- Untouched-test period accessed: **false**
- Dataset rows loaded from the real historical dataset: **0**
- Dataset files or database state modified: **false**
- Production / DEMO / LIVE state modified: **false**
- Docker build performed: **false**
- Workers: **1**
