# Stage 3AT Independent Harness Audit

## Decision

**CONDITIONAL PASS — SPECIFIC ISSUES REQUIRE RESOLUTION**

The frozen Stage 3AS harness (`7b146bd7bf372db2dcf84ae08aba44cd9238e736`,
frozen by `ef9db63516cd96375f5b18ee834101e86b43a728`) was independently audited
against the frozen Stage 3AP preregistration
(`a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484`).

The core accounting, execution, cost, metric, gate, timing, and period-label
logic reproduces independently on synthetic fixtures. However, three concrete
defects were found that permit runtime bypass or contradict the frozen data
boundary. They must be resolved in an isolated, separately authorized Stage 3AS
correction and re-freeze before any historical development or validation
evaluation is authorized.

This audit does **not** authorize historical evaluation, does not run any
historical evaluation, and does not modify Stage 3AS history.

## Scope and non-actions

- Audit packet: `backend/tests/test_stage3at_independent_audit.py`,
  `docs/research/stage3at/independent_audit.json`, and the seven Stage 3AT
  audit documents.
- Frozen artifacts verified:
  - Stage 3AS source and docs against
    `docs/research/stage3as/SHA256SUMS` (15/15 `OK`).
  - Stage 3AS manifest SHA-256
    `be42e50e5277dcc91f56ade330e15361bdb1c5c5e78c5cd10d85e5b7f2a61151`.
  - Stage 3AS evaluation config hash
    `7da3ab21ddb0454fd601d7af19b987db640fc0746cf33c8e38f7ac732b465510`.
  - Stage 3AQ candidate source
    `6f3635715b4f65362b3019dcd0d22b3d237c121fb8777825eac714b08b40c8a6`.
  - Stage 3AR audit JSON
    `5b7e4fbeae5ab420dbc5fbb7e9b589c0a30adf1462dd604602e0cea45189343a`.
  - Stage 3AP preregistration and `SHA256SUMS` verified.
- Historical access counters:
  - Historical OHLCV rows accessed: **0**
  - Historical candidate evaluations: **0**
  - Quarantine accessed: **false**
  - Untouched test accessed: **false**
  - DEMO/LIVE/production modified: **false**
- Dataset file metadata was not parsed; no historical row, price, timestamp list,
  or OHLCV value was loaded. All behavioral fixtures are hand-built synthetic
  4h candles or hand-built synthetic trade/equity rows.

## Verification results

| Check | Result |
|---|---|
| Stage 3AS + Stage 3AT + Stage 3AQ + Stage 3AR suites | `153 passed, 4 xfailed` |
| Protected Stage 3AL + Stage 3AM suites | `61 passed` |
| Stage 3AT suite with `PYTHONHASHSEED=1` | `21 passed, 4 xfailed` |
| Stage 3AT suite with `PYTHONHASHSEED=999` | `21 passed, 4 xfailed` |
| Ruff check (Stage 3AS source, Stage 3AS tests, Stage 3AT tests) | `All checks passed!` |
| Ruff format check | all 9 files formatted |
| Mypy (Stage 3AS package) | `Success: no issues found in 7 source files` |
| Stage 3AS `SHA256SUMS` | 15/15 `OK` |
| Stage 3AP `SHA256SUMS` | `OK` |

The four `xfailed` tests are strict `xfail` regression encodings of the three
audit findings below. They are expected to fail against the frozen Stage 3AS
source and will report `XPASS` (a suite failure) once the findings are fixed.

## Blocking findings

### Finding A — Frozen configuration is not enforced by `EvaluationConfig.validate`

- Severity: **high / blocking**
- Location: `backend/app/services/backtest/stage3as/config.py`,
  `EvaluationConfig.validate`; consumed by
  `backend/app/services/backtest/stage3as/harness.py`, `evaluate_candles`.
- Defect: `validate()` forbids changing thresholds, seeds, sample floors, worker
  count, and safety flags, but it accepts a caller-replaced `initial_equity` or
  `default_cost_scenario`. The module docstring promises that "No value may be
  relaxed at runtime" and the preregistration fixes primary statistics at base
  cost with initial equity 1000.
- Demonstrated effect:
  - `replace(FROZEN_CONFIG, default_cost_scenario="optimistic").validate()`
    succeeds (`config_hash` prefix `f2b5c2731d4d`).
    `evaluate_candles(..., config=cfg, cost_scenario_name="optimistic")` runs and
    reports `"cost_scenario": "optimistic"` as the primary statistical scenario.
  - `replace(FROZEN_CONFIG, initial_equity=Decimal("1000000")).validate()`
    succeeds (`config_hash` prefix `ae3bf8bf5542`), changing sizing and all
    monetary results.
- Required resolution: reject any non-frozen `initial_equity` or
  `default_cost_scenario` in `validate()`, or require the exact frozen config
  identity/hash at every public evaluation entry point. Add regression tests for
  both fields.

### Finding B — Caller-supplied `SampleSize` can force G2 PASS below the floors

- Severity: **high / blocking**
- Location: `backend/app/services/backtest/stage3as/harness.py`,
  `evaluate_candles(..., sample_size=...)`.
- Defect: the public function accepts `sample_size: SampleSize | None` and uses
  it verbatim for G2 instead of deriving actual total, validation, and
  entry-quarter counts. A caller can therefore manufacture a PASS sample-size
  gate independent of the evaluator's real trades.
- Demonstrated effect: on a synthetic fixture with one actual trade, default
  `evaluate_candles` reports G2 `INCONCLUSIVE`; passing
  `SampleSize(total_trades=60, validation_trades=20, entry_quarters=8)` reports
  G2 `PASS` while `candidate.trade_count == 1`.
- Required resolution: remove the public override from `evaluate_candles` (or
  reject any supplied value that differs from actual counts) and keep internal
  combined counts derived solely from artifacts. Add a regression test that
  below-floor artifacts can never produce G2 `PASS`.

### Finding C — `load_authorized_candles` parses forbidden-period OHLCV values despite its boundary claim

- Severity: **medium / blocking boundary discrepancy**
- Location: `backend/app/services/backtest/stage3as/data.py`,
  `load_authorized_candles`.
- Defect: the docstring states that rows outside the requested authorized split
  "are skipped after reading only their timestamp metadata (never their OHLCV
  values)". The implementation calls `json.loads(actual_path.read_text())` on
  the entire dataset before filtering, so JSON parsing materializes all rows,
  including quarantine and untouched-test OHLCV values, before they are skipped.
  Forbidden-period *candle construction* and evaluation do not occur, and a
  forbidden `period` argument is rejected before file access, but the literal
  data-boundary claim is false.
- Required resolution: stream/filter rows before parsing OHLCV values, or revise
  the boundary contract and obtain explicit approval for that revised access
  model. Add a regression/instrumentation test proving forbidden OHLCV values are
  never parsed when loading an authorized split.

## Non-blocking observations

- Candidate exit-bar behavior (no same-bar re-entry after an exit bar) and
  stop-trigger quantization were already documented and accepted by Stage 3AR;
  the Stage 3AT independent probes found no contradiction with Stage 3AP
  economics.
- `combine_period_results` validates labels, preregistration hash, config hash,
  and period adjacency, and reconciles pooled scaling; it assumes its source
  artifacts are genuine harness outputs (the authorized entry point supplies
  them internally).
- G10 uses clustered net-expectancy R for the cluster leg, consistent with the
  Stage 3AS design; its `PORTFOLIO` block leg is independently verified.
- Skipped/rejected entries are visible as `entry_skipped` events with reason and
  do not silently become trades; independent replay found no disappearance of
  executed orders.

## Independent verification summary

- All three cost scenarios independently replayed:
  optimistic 34 bp RT, base 50 bp RT, conservative 96 bp RT.
- Entry/exit fill prices, adverse costs, fees, cash, position value, equity,
  net PnL, final equity, reconciliation residual, and cost monotonicity matched
  independent recomputation for target and gap-through-stop fixtures.
- Metrics independently recomputed from hand-built trades: gross expectancy,
  net expectancy R, total gross/net/cost components, top-1/top-3/ex-top-3
  concentration, win rate, planned-risk sum, daily equity/returns, max drawdown,
  fold boundaries/stability, stationary block and clustered bootstrap CIs,
  and buy-and-hold benchmark fills/fees.
- All 14 gates and decision precedence were exercised, including the exact
  below-floor INCONCLUSIVE matrix and critical-gate FAIL precedence.

## Final decision

**CONDITIONAL PASS — SPECIFIC ISSUES REQUIRE RESOLUTION**

No historical evaluation is authorized by this audit. Resolve Findings A, B,
and C in an isolated Stage 3AS correction packet with regression tests, re-freeze
the corrected harness, and re-audit before requesting development/validation
evaluation authorization.
