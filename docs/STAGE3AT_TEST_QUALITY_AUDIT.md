# Stage 3AT Test Quality Audit

## Scope

This audit assessed the frozen Stage 3AS suite
(`backend/tests/test_stage3as_harness.py`) and added an independent adversarial
suite (`backend/tests/test_stage3at_independent_audit.py`) that uses synthetic
fixtures only and recomputes expected values from first principles.

## Existing Stage 3AS test suite assessment

- File count: 68 tests in `backend/tests/test_stage3as_harness.py`, all passing
  unchanged.
- Strengths:
  - Synthetic-only fixtures; no historical OHLCV loading.
  - Covers indicator warm-up, entry/exit/gap-stop/end liquidation events,
    ledger reconciliation, all three cost scenarios, metrics, bootstraps,
    fold stability, benchmarks, period authorization, all gates, and decision
    precedence.
  - Uses frozen config and explicit expected values for many metric/gate cases.
- Limitations found by adversarial review:
  - Shared implementation/design assumptions with the frozen harness; tests do
    not attempt to mutate `EvaluationConfig` fields that `validate()` failed to
    freeze.
  - Tests exercise `evaluate_candles` using the default derived sample size and
    do not attempt the public `sample_size` override bypass.
  - Loader boundary tests do not verify that skipped historical rows' OHLCV
    values are never parsed; the docstring claim could pass by inspection.
  - Test coverage of `combine_period_results` mostly checks happy-path
    development/validation reconciliation, not forged artifact internals.
- No existing Stage 3AS tests were weakened, skipped, deleted, or modified.

## Independent Stage 3AT test suite

File: `backend/tests/test_stage3at_independent_audit.py` (25 test functions:
21 passing, 4 strict xfails encoding blocking findings).

Independent methods:

- Hand-built synthetic 4h candles with explicit warm-up, pullback,
  stabilization, signal, entry, target/stop/gap, and liquidation behavior.
- Independent Decimal replay of fill prices, fees, cash, position value,
  equity, PnL, and final reconciliation for target and gap-stop fixtures across
  all three cost scenarios.
- Hand-built trades/equity rows/fold points to recompute every metric, daily
  return, drawdown, concentration, and stability expectation.
- Independent `random.Random` reference implementations of stationary block and
  clustered bootstrap percentile intervals.
- Independent benchmark fill/fee/final-equity arithmetic.
- Complete G1-G14 threshold/branch matrix and explicit decision-precedence
  cases.
- Period label/range/calendar boundary tests and future-mutation no-lookahead
  tests.
- Source/hash identity tests for frozen preregistration, Stage 3AS files,
  Stage 3AQ candidate, and Stage 3AR audit JSON.

## Strict xfail findings encoded as regression tests

1. `test_finding_a_primary_cost_configuration_is_frozen` — fails because
   `EvaluationConfig.validate` accepts an optimistic primary scenario.
2. `test_finding_a_initial_equity_is_frozen` — fails because `validate` accepts
   a changed initial equity.
3. `test_finding_b_caller_sample_size_cannot_override_actual_counts` — fails
   because public `evaluate_candles(..., sample_size=...)` can force G2 PASS on
   a one-trade fixture.
4. `test_finding_c_loader_does_not_parse_forbidden_ohlcv_values` — fails because
   the loader source contains whole-file `json.loads(actual_path.read_text())`
   before filtering.

Because these are `xfail(strict=True)`, the suite reports them as expected
failures against frozen Stage 3AS; after a future correction they will report
XPASS and force the audit test to be updated to a normal passing regression
assertion.

## Verification commands and results

| Command | Result |
|---|---|
| `.venv/bin/pytest -q -o addopts='' -p no:xdist backend/tests/test_stage3as_harness.py backend/tests/test_stage3at_independent_audit.py backend/tests/test_stage3aq_trend_pullback_continuation.py backend/tests/test_stage3ar_independent_audit.py` | `153 passed, 4 xfailed` |
| `PYTHONPATH=. .venv/bin/pytest -q -o addopts='' -p no:xdist backend/tests/test_stage3al_btcusdt_4h_donchian_55_20.py backend/tests/test_stage3am_harness_audit.py` | `61 passed` |
| `.venv/bin/ruff check backend/app/services/backtest/stage3as backend/tests/test_stage3as_harness.py backend/tests/test_stage3at_independent_audit.py` | `All checks passed!` |
| `.venv/bin/ruff format --check ...` | all 9 files formatted |
| `.venv/bin/mypy backend/app/services/backtest/stage3as` | `Success: no issues found in 7 source files` |
| `PYTHONHASHSEED=1` Stage 3AT suite | `21 passed, 4 xfailed` |
| `PYTHONHASHSEED=999` Stage 3AT suite | `21 passed, 4 xfailed` |
| `sha256sum -c docs/research/stage3as/SHA256SUMS` | 15/15 `OK` |
| `sha256sum -c docs/research/stage3ap/SHA256SUMS` | `OK` |

Single-worker execution was used (`-p no:xdist`); no Docker builds, service
changes, database changes, or dataset modifications were performed.

## Test quality conclusion

The frozen Stage 3AS suite is broad and non-trivial, but it missed three
adversarial bypass/boundary defects. The independent Stage 3AT suite closes
those gaps while preserving the frozen Stage 3AS suite and history. Test quality
is sufficient for the conditional decision; it does not substitute for
correcting Findings A, B, and C.
