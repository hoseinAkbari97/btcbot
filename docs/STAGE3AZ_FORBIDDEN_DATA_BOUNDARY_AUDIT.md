# Stage 3AZ Forbidden Data Boundary Audit

## Decision

**ENFORCED.** No historical OHLCV row was loaded, parsed, or evaluated during
Stage 3AZ. No historical backtest or candidate evaluation was run. The
quarantine period (2024-01-01 to 2024-07-01) and untouched test period
(2024-07-01 onward) were never accessed. Only synthetic deterministic fixtures
and source-code/documentation inspection were used.

## Audited boundaries

- `backend/app/services/backtest/stage3as/config.py` — frozen split boundaries,
  forbidden period names, and pinned dataset metadata.
- `backend/app/services/backtest/stage3as/data.py:64-130` —
  `assert_period_authorized`, `assert_range_authorized`,
  `assert_candles_authorized`; forbidden periods/ranges/timezone/overlap checks.
- `data.py:282-380` — incremental `_JsonRowScanner` / `_iter_dataset_rows` and
  `load_authorized_candles`; forbidden period is rejected in
  `assert_period_authorized` before path/hash/scan access; scanner structurally
  skips non-selected row values without decoding them, then parses only
  authorized rows; pinned hash check occurs before row scanning.
- `backend/app/services/backtest/stage3as/harness.py` —
  `run_authorized_evaluation` and `run_authorized_development_and_validation`
  call `validate_config` and `assert_period_authorized` before loading data;
  `evaluate_candles` rejects synthetic candles overlapping forbidden periods.

## Independent Stage 3AZ tests

- `test_forbidden_periods_ranges_and_loader_boundary_rejected_before_data`
  monkeypatches out file hashing/loading to prove forbidden period
  (`quarantine`, `test_untouched`, unknown) and forbidden range accesses fail
  before any file/hash/loader call; also checks authorized development
  boundaries and timezone-aware UTC requirement.
- `test_forbidden_ohlcv_payload_never_decoded_by_incremental_scanner` creates
  synthetic JSON with sentinel forbidden OHLCV values on both sides of an
  authorized synthetic window plus malformed forbidden token; monkeypatches
  `json.loads` and asserts forbidden payload text is never passed to the JSON
  decoder while authorized rows are decoded. This uses temporary synthetic
  files under `tmp_path`, never the pinned historical dataset.
- `test_evaluate_candles_rejects_forbidden_synthetic_overlap` passes a synthetic
  candle at 2024-01-01 boundary and verifies rejection with forbidden-period
  overlap error; also rejects label `quarantine`.
- Stage 3AX forbidden-data tests remain passing in the Stage 3AX suite
  (`test_forbidden_period_rejected_before_any_file_access`,
  `test_forbidden_ohlcv_payloads_are_never_parsed`,
  `test_forbidden_boundary_timestamps_are_exclusive`,
  `test_validate_evaluation_candles_rejects_forbidden_synthetic_overlap`,
  `test_forbidden_non_utf8_ohlcv_payload_is_skipped_without_decoding`).

## Audit actions actually performed

- Read Stage 3AX/3AY reports and Stage 3AS implementation source/documentation.
- Built new deterministic Stage 3AZ synthetic fixtures using explicit Decimal
  arithmetic and frozen constants; fixture module never reads files or market
  data and does not import historical loaders.
- Ran pytest suites and static checks; headings/tests involving
  `run_authorized_evaluation` either used forged configs (rejected before
  data access), forbidden periods (rejected before loader), or mocked loaders.
- No dataset file was opened for evaluation; no database, Docker, network
  fetch, DEMO, LIVE, or production state was touched.

## Explicit safety record

| Check | Recorded value |
| --- | --- |
| Historical OHLCV rows accessed for evaluation | 0 |
| Historical candidate evaluations / backtests run | 0 |
| Real historical dataset rows loaded/parsed | 0 |
| Development/validation evaluation run | false |
| Quarantine accessed | false |
| Untouched test period accessed | false |
| Synthetic deterministic fixtures only | true |
| Database/Docker/volumes/services/production/DEMO/LIVE modified | false |

The only external files read were repository source, documentation, and
temporary synthetic test files; no historical evaluation command was needed to
test artifact validation.
