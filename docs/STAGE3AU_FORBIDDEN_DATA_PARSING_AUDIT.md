# Stage 3AU Forbidden-Data Parsing Audit

## Scope

This document records resolution of Stage 3AT **Finding C**: the authorized
dataset loader parsed the entire pinned JSON file with
`json.loads(actual_path.read_text())` before filtering rows, meaning
forbidden-period OHLCV values were materialized even though no forbidden candle
was constructed or evaluated.

The approved data-access boundary contract was **not** revised. No forbidden
period was authorized, and no quarantine or untouched-test row was read from the
real dataset during this stage.

## Original Stage 3AT exploit

`load_authorized_candles` called:

```python
rows = json.loads(actual_path.read_text())
```

on the whole pinned file and only afterwards discarded rows outside the
requested authorized split. The docstring claimed skipped rows' OHLCV values
were never read, which was false.

## Root cause

Whole-file JSON decoding necessarily parses every string, number, object, and
array representation in forbidden-period rows before any timestamp filter can
run.

## Correction

`backend/app/services/backtest/stage3as/data.py` now implements an incremental
byte-stream structural scanner (`_JsonRowScanner`) used by
`_iter_dataset_rows`:

1. The file SHA-256 is verified first, as before.
2. The scanner walks the top-level JSON array object by object on a buffered
   binary reader.
3. For each row, it reads object key names and captures/decodes only the
   top-level `open_time` value needed for timestamp classification.
4. Every other value — notably OHLCV numbers/strings, nested objects, arrays,
   and malformed forbidden payloads — is skipped structurally without calling
   `json.loads`, `Decimal`, or any numeric conversion/validation.
5. Only when `start <= open_time < end_exclusive` is the row's raw text re-read
   and parsed into a row object. That authorized row then undergoes normal
   candle construction and validation.
6. Forbidden/out-of-range rows yield `None`; no row dictionary, candle object,
   price value, or OHLCV field reaches downstream code.
7. Row count, 4h continuity, ordering, duplicate timestamps, and authorized
   period bar counts are still enforced across the whole dataset.
8. Malformed timestamps raise `ValueError`. Malformed OHLCV data in an
   authorized row raises an explicit `ValueError` identifying invalid authorized
   candle OHLCV data.

Boundary behavior:

- `start` is inclusive.
- `end_exclusive` is exclusive.
- Rows before `start` and rows at/after `end_exclusive` are skipped without
  OHLCV parsing.

Object key names are decoded as part of JSON structure scanning, and the
top-level `open_time` value is decoded for classification. No forbidden-period
OHLCV value is decoded, converted, validated, or passed to any downstream
object.

## Regression tests

Added in `backend/tests/test_stage3au_remediation.py`:

- `test_finding_c_scanner_never_parses_forbidden_ohlcv_values` — mixed-period
  input with forbidden rows before, at, and after the boundary, including
  nested payloads; a `json.loads` spy proves no forbidden OHLCV marker reaches
  any `json.loads` call.
- `test_finding_c_scanner_skips_malformed_forbidden_ohlcv_payload` — a forbidden
  row containing a malformed bare numeric token (`1.2.3`) is skipped without
  parsing while the authorized row still parses.
- `test_finding_c_loader_boundary_and_mixed_period_safety` — end-to-end
  authorized load from a temporary synthetic dataset with forbidden rows before
  and after the selected split; proves authorized values are exact and no
  forbidden marker reaches `json.loads`.
- `test_finding_c_loader_skips_forbidden_malformed_payload` — loader-level
  malformed forbidden payload is skipped safely.
- `test_finding_c_authorized_malformed_ohlcv_fails_validation` — invalid OHLCV
  in an authorized row raises an explicit `ValueError`.
- `test_finding_c_malformed_timestamps_fail_safely` — invalid or missing
  `open_time` raises `ValueError`.
- `test_finding_c_scanner_boundary_classification` — exact inclusive/exclusive
  timestamp classification.

These tests use temporary synthetic JSON files only. They do not read the real
historical dataset.

## Verification result

All listed tests pass. Forbidden-period OHLCV payloads are never parsed or
validated. Authorized rows parse and validate normally. Mixed-period files,
forbidden rows before/after authorized rows, boundary timestamps, malformed
forbidden payloads, malformed timestamps, and authorized malformed OHLCV all
behave as specified. The pre-existing test confirming rejected periods fail
before any file/path access continues to pass.
