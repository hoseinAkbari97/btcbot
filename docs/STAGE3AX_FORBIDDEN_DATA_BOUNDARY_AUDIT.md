# Stage 3AX Forbidden Data Boundary Audit

## Scope and result

This audit independently re-verified the forbidden-period authorization and
incremental dataset parsing boundary introduced by Stage 3AU and carried
through Stage 3AW. **No residual defect was found in the forbidden-period data
boundary.** All checks used temporary synthetic JSON files and synthetic
candles only. The real pinned historical dataset at `DATASET_PATH` was not
opened, hashed, loaded, parsed, or evaluated during Stage 3AX.

## Authorization boundary

- Forbidden period names are `quarantine` and `test_untouched`; authorized names
  are `development` and `validation`.
- `assert_period_authorized` rejects forbidden periods before split lookup.
- `load_authorized_candles` calls `validate_config` and
  `assert_period_authorized` before path resolution, existence check, file
  hashing, or row iteration.
- Independent instrumentation replaced `stage3as_data.file_sha256` and
  `stage3as_data._iter_dataset_rows` with failing recorders; calling
  `assert_period_authorized` and `load_authorized_candles` for `quarantine`,
  `test_untouched`, `unknown`, `all`, `full_history`, and `both` raised
  `ValueError` with **zero** file/loader calls.
- `validate_evaluation_candles` rejects empty input, forbidden labels, and any
  synthetic candle range overlapping a forbidden split. It also rejects
  authorized labels outside their frozen split envelope.
- `_assert_exact_period` requires exact authorized boundaries, exact bar count
  (`4380` development, `2190` validation), and rejects empty authorized input
  before candidate execution.

## Incremental forbidden-payload parsing boundary

`_JsonRowScanner` walks the pinned JSON array structurally, extracts only the
row's `open_time` string and JSON property names needed to locate it, and skips
all other raw values byte-wise without decoding them. `_iter_dataset_rows`
re-reads and calls `json.loads` on a row **only** when
`start <= open_time < end_exclusive`.

Independent adversarial fixtures and instrumentation verified:

- Temporary synthetic files mixed an authorized row with forbidden rows
  containing `FORBIDDEN_*` marker values, including an intentionally invalid
  bare JSON token in an OHLCV field. A recording wrapper around `json.loads`
  confirmed no parser payload contained any forbidden marker; marker values
  were never decoded while the authorized row parsed normally.
- Forbidden rows can contain invalid UTF-8 bytes in an OHLCV string value:
  the scanner skipped the row and yielded `row=None` without decoding or
  raising, while still yielding the authorized row.
- Boundary timestamps are half-open and exclusive:
  - `2022-12-31T20:00:00Z` remains inside the final development bar;
  - `2023-01-01T00:00:00Z` begins validation and is selected only for the
    validation range;
  - `2024-01-01T00:00:00Z` (quarantine start) and
    `2024-07-01T00:00:00Z` (untouched-test start) were skipped and their
    OHLCV payload strings never entered `json.loads`.
- For an authorized range ending exactly at `2024-01-01T00:00:00Z`, only the
  `2023-01-01T00:00:00Z` row was decoded; quarantine/test rows were not.

## Residual scope note

- JSON property names and each row's `open_time` string are structurally read
  and decoded even for forbidden rows so the scanner can locate the timestamp.
  OHLCV/other payload values for forbidden rows are never parsed.
- The parser still requires the pinned path and verifies the file SHA-256
  before iterating in `load_authorized_candles`; Stage 3AX did not invoke that
  loader against the real dataset.
- Any future change to dataset JSON structure or row schema must preserve this
  scanner contract and be re-audited.

## Test and safety record

- Relevant independent tests passed:
  `test_forbidden_period_rejected_before_any_file_access`,
  `test_forbidden_ohlcv_payloads_are_never_parsed`,
  `test_forbidden_boundary_timestamps_are_exclusive`,
  `test_forbidden_non_utf8_ohlcv_payload_is_skipped_without_decoding`,
  `test_validate_evaluation_candles_rejects_forbidden_synthetic_overlap`.
- Historical OHLCV rows accessed for evaluation: **0**
- Historical candidate evaluations performed: **0**
- Quarantine accessed: **false**
- Untouched-test accessed: **false**
- DEMO/LIVE/production state modified: **false**
- Temporary synthetic JSON fixtures only; no historical data backtest was run.
