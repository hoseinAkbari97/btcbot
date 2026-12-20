# Stage 3AS — Synthetic Test Report

**Status:** ALL SYNTHETIC TESTS PASS  
**Date:** 2026-12-20  
**Test file:** `backend/tests/test_stage3as_harness.py`  
**SHA-256:** `b7a381b5b1070a02f983c440a0afde7a4d84c2dcb40a57508f853699fe70111e`  
**Scope:** 32 test functions / 68 collected cases (parameterized)  
**Data used:** deterministic synthetic candles only; zero historical OHLCV rows

## 1. Test environment and commands

Environment: Python 3.13.14, pytest 8.3.4, ruff 0.9.6, mypy 1.15.0. All pytest
commands used a single worker (`-p no:xdist`; no parallel execution).

| Command | Result |
|---|---|
| `.venv/bin/pytest -q -o addopts='' -p no:xdist backend/tests/test_stage3as_harness.py backend/tests/test_stage3aq_trend_pullback_continuation.py backend/tests/test_stage3ar_independent_audit.py` | `132 passed in 6.48s` |
| `.venv/bin/pytest -q -o addopts='' -p no:xdist backend/tests/test_stage3as_harness.py` | `68 passed in 5.62s` |
| `PYTHONPATH=. .venv/bin/pytest -q -o addopts='' -p no:xdist backend/tests/test_stage3al_btcusdt_4h_donchian_55_20.py backend/tests/test_stage3am_harness_audit.py` | `61 passed in 3.00s` |
| `PYTHONHASHSEED=1 .venv/bin/pytest -q -o addopts='' -p no:xdist backend/tests/test_stage3as_harness.py` | `68 passed in 5.78s` |
| `PYTHONHASHSEED=999 .venv/bin/pytest -q -o addopts='' -p no:xdist backend/tests/test_stage3as_harness.py` | `68 passed in 5.40s` |
| `.venv/bin/ruff check backend/app/services/backtest/stage3as backend/tests/test_stage3as_harness.py` | `All checks passed!` |
| `.venv/bin/ruff format --check backend/app/services/backtest/stage3as backend/tests/test_stage3as_harness.py` | `8 files already formatted` |
| `.venv/bin/mypy backend/app/services/backtest/stage3as` | `Success: no issues found in 7 source files` |

Single-worker resource measurement for the 132-test combined run: elapsed
7.36 s, maximum RSS 78,688 KiB (~77 MiB), target <= 4 GB, hard cap <= 6 GB.

## 2. Synthetic fixtures

Two deterministic synthetic fixtures were built in test code without any
historical data:

1. **Target-exit fixture:** 252 rising synthetic 4h candles. A pullback close
   followed by a completed stabilization up-bar produces one candidate entry
   and a target exit. The harness returns one trade, a positive net result,
   exact ledger reconciliation, target exit reason, and deterministic outputs.
2. **Gap-through-stop fixture:** the same signal path followed by a large gap
   down through the initial stop. The candidate exits at the gapped open,
   producing a gap-through stop below `initial_stop_trigger` and exact ledger
   reconciliation.

The suite also constructs small synthetic `Trade`/`RunResult` objects with
hand-computed expected values for unit-level statistics, ledger corruption, and
benchmark checks. Expected values are computed independently in the tests
rather than by calling harness helper functions.

## 3. Independent coverage summary

| Area | What the tests independently verify |
|---|---|
| Configuration and costs | Frozen thresholds, 40/15 admissibility, 60/20/8 PASS floors, 34/50/96 bp round-trip mapping, rejection of every attempted relaxation or historical/test-authorization enablement |
| Preregistration and candidate | Exact SHA-256 `a63a17f5...c484`, Stage 3AQ strategy identity/version, cost component mapping, unknown scenario rejection |
| Authorization boundaries | Rejection of quarantine/test/all/unknown labels, exact split ranges, naive/non-UTC timestamps, overlapping ranges, wrong labels; monkeypatched path resolution/loader proves forbidden labels are rejected before file access |
| No all-period command | Keyword-only `period` parameter with no default; no `run_all...` fallback; two-period function requires explicit development/validation names |
| Dataset boundary | Metadata check confirms file SHA-256 match, 12,414 bars/gap metadata, and `ohlcv_rows_loaded is False` |
| Input validation | Non-closed bar, missing 4h bar, reversed/out-of-order sequence, invalid OHLC, insufficient warm-up rejected |
| No lookahead | Signal at bar `t` is identical under arbitrary mutation of every future bar; truncated prefix without bar `t` yields no signal |
| Determinism and artifact | Repeated synthetic evaluations are exactly equal; all required artifact sections, gate fields, three scenarios, and ledger audits are present |
| Ledger audit | Independent cash/mark replay; mutation of net PnL, entry fill, fee, negative cost component, timestamp, entry latency, exit reason, optimistic impact, final equity, and reconciliation is detected |
| Gap stops | Gap-through and normal stops classified and reported with count, trade IDs, net PnL, loss beyond initial risk, mean/worst realized R |
| Trade statistics | Independent expected values for gross bp, net R, win rate, totals, all cost components, top-1/top-3/ex-top-3 shares, ex-top-3 net PnL, and empty sample |
| Bootstrap CIs | Harness stationary block and cluster bootstraps match independent reference implementations exactly for fixed seeds; single/empty and one-cluster samples return null bounds |
| Folds | Exact fold boundaries, net PnL by fold, shares, non-negative count, 75% max-share failure, <2 non-negative failure, non-positive total failure, out-of-bounds exit rejected |
| Daily curve and drawdown | Exact UTC day collapse, simple returns, independent max drawdown |
| Benchmarks and risk | Bar-weighted exposure fraction, full independent B&H fill/fee arithmetic, zero-exposure case, exposure alias equality, 50% notional/1% risk/cash-cap/one-position checks |
| G1–G14 | All-PASS synthetic gate metric set, each gate's threshold boundary, missing-evidence INCONCLUSIVE, G2 sample sizes 60/59/40/39/0 and validation 20/19/15/14/0 and quarters 8/7/0, G10 sign/significance agreement, decision precedence |
| Combined dev+val | Bar-index offsets, trade IDs, source period decisions, exact boundary/chronology rejection, label/hash/config rejection, pooled monetary reconciliation, curve endpoint equals final equity, combined short sample remains INCONCLUSIVE |
| Manifest | Verifies preregistration hash, Stage 3AQ/3AR commit provenance, dataset identity, no-load flags, explicit no-historical-evaluation authorization block, source hashes, runtime limits |
| Isolation | Candidate and harness absent from production registry |

## 4. Explicit non-evaluation statement

Every test in `test_stage3as_harness.py` uses synthetic fixture data. The
dataset file was touched only for byte hashing and manifest metadata reads.
No historical OHLCV row was parsed or passed to the candidate, and no
historical performance metric or gate result was produced. Passing synthetic
tests demonstrates harness mechanics and contract compliance only; it is not
evidence of candidate profitability.
