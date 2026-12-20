# Stage 3AT Audit Decision

## Decision

**CONDITIONAL PASS — SPECIFIC ISSUES REQUIRE RESOLUTION**

This is the exact Stage 3AT final decision. It is not a PASS. It does not
authorize historical development/validation evaluation, quarantine access, or
untouched-test access.

## Basis

The frozen Stage 3AS harness (`7b146bd7bf372db2dcf84ae08aba44cd9238e736`, frozen
by `ef9db63516cd96375f5b18ee834101e86b43a728`) was independently verified on
synthetic data for:

- Stage 3AP indicator, entry, exit, stop/gap, timing, sizing, risk, cost,
  metric, benchmark, bootstrap, fold, gate, and period-boundary semantics.
- Exact accounting replay across optimistic (34 bp RT), base (50 bp RT), and
  conservative (96 bp RT) scenarios, including fees, cash, position value,
  equity, PnL, final reconciliation, gap stops, skipped entries, and final
  liquidation.
- All G1-G14 gates, exact sample-size floor boundaries, and decision precedence.
- Temporal integrity/no-lookahead and authorization checks.
- Frozen hashes, protected test suites, Ruff/format/mypy, and hash-seed
  determinism.

Three blocking issues remain:

1. **Finding A** — `EvaluationConfig.validate()` does not enforce frozen
   `initial_equity == 1000` or `default_cost_scenario == "base"`. Callers can
   pass a replaced config to a public evaluation entry point and change primary
   statistics cost scenario or initial capital.
2. **Finding B** — public `evaluate_candles(..., sample_size=...)` trusts a
   caller-supplied `SampleSize` for G2. A one-trade synthetic run can be made to
   report G2 PASS with fabricated counts `(60, 20, 8)`, bypassing the
   preregistered sample floor and PASS-rejection rule.
3. **Finding C** — `load_authorized_candles` parses the entire pinned historical
   JSON file (`json.loads(actual_path.read_text())`) before filtering rows,
   contradicting its claim that skipped rows' OHLCV values are never read.
   Forbidden labels are rejected before file access and forbidden candles are not
   constructed/evaluated, but the data-boundary claim is false and forbidden
   OHLCV values are materialized during an authorized load.

## Required resolution before any evaluation authorization

1. Enforce frozen configuration identity:
   - Reject any config whose `initial_equity != Decimal("1000")` or
     `default_cost_scenario != "base"` in `validate()` and/or require exact
     frozen config hash at all public entry points.
   - Add regression tests for both fields and confirm `evaluate_candles` cannot
     run with a replaced primary cost scenario or equity.
2. Remove or strictly validate caller-supplied `SampleSize`:
   - Derive G2 counts solely from actual evaluated/combined artifacts; reject any
     mismatch, or remove the public parameter.
   - Add a regression test proving below-floor artifacts can never yield G2 PASS.
3. Correct or formally re-approve the loader boundary:
   - Stream/filter rows so forbidden OHLCV fields are not parsed/materialized, or
     obtain explicit approval for a revised boundary contract.
   - Add a regression/instrumentation test proving forbidden OHLCV values are not
     tagged before filtering.

All three fixes are harness-only corrections and do not alter Stage 3AP economic
assumptions, strategy rules, costs, periods, or gates. They must be made in an
isolated correction commit, preserve Stage 3AS history, re-freeze the corrected
harness with updated manifest/hashes, and receive a follow-up independent audit
before development/validation evaluation authorization is requested.

## Explicit safety and boundary record

- Historical OHLCV rows accessed: **0**
- Historical candidate evaluations: **0**
- Historical metrics/backtests/optimizations run: **none**
- Quarantine accessed: **false**
- Untouched test accessed: **false**
- DEMO/LIVE/production modified: **false**
- Dataset/DB/services modified: **false**
- Single worker: **true** (`-p no:xdist`, single process)
- Stage 3AS frozen files modified: **false**

## Non-blocking observations retained

- Stage 3AR-accepted stop-trigger quantization and no-same-bar-reentry behavior
  remain non-blocking interpretations; no strategy amendment is needed.
- G13 correctly FAILS on a synthetic gap-stop loss fixture where higher cost
  scenarios size smaller and lose less; this is a ledger property detected by the
  frozen gate, not a cost calculation inconsistency. It is one reason G13 is a
  required report and cannot be assumed automatically monotonic on losing paths.
- `combine_period_results` enforces labels, hashes, adjacency, and pooled
  reconciliation but assumes source artifacts are genuine harness outputs.

## Final statement

Stage 3AT is complete as an independent audit. The harness is **not yet safe to
authorize for historical development/validation evaluation** until Findings A,
B, and C are resolved in a separately authorized Stage 3AS correction and
re-audit.
