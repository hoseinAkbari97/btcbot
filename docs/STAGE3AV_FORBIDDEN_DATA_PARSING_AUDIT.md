# Stage 3AV Forbidden-Period OHLCV Parsing Audit (Finding C)

## Decision for this finding

**RESOLVED — NO RESIDUAL ISSUE FOUND**

Independent adversarial synthetic JSON fixtures and parser instrumentations
confirm forbidden/out-of-range OHLCV values are skipped structurally without
being decoded, converted, validated, or passed downstream, while authorized
rows are parsed and validated normally.

## Original Stage 3AT exploit

Stage 3AT demonstrated that the loader used ordinary whole-file JSON parsing
that decoded and validated forbidden-period OHLCV payloads before filtering by
timestamp. As a result, forbidden rows were accessed/parsed in memory, and
malformed forbidden payloads could cause parsing/validation errors even though
those periods must never be touched.

## Stage 3AU correction audited

`backend/app/services/backtest/stage3as/data.py` introduced an incremental
byte-stream scanner (`_JsonRowScanner` and `_iter_dataset_rows`). It walks the
JSON array structurally, decodes object keys and the top-level `open_time` for
classification only, skips every other value for forbidden/out-of-window rows
without decoding it, and re-reads/parses only authorized row text with
`json.loads`. `load_authorized_candles` rejects forbidden periods before path,
hash, or loader access and validates only authorized candles.

## Independent adversarial reproduction attempts

All fixtures were temporary synthetic files under pytest `tmp_path`; no real
dataset file was read for row parsing.

1. **Forbidden payload markers.** Built rows before the authorized start,
   inside the authorized period but outside the requested subrange, and at/after
   the exclusive end, with nested JSON objects and string markers in OHLCV
   fields. Instrumented `stage3as_data.json.loads` and `stage3as_data.Decimal`.
   Observed:
   - authorized rows were returned with exact expected values (`open="200"`,
     `close="202.5"`, `open="202"`, etc.);
   - forbidden rows yielded no row object downstream;
   - no forbidden marker appeared in any text passed to `json.loads` or any
     value passed to `Decimal`.
2. **Malformed bare tokens inside forbidden values.** Replaced forbidden OHLCV
   strings with malformed JSON numeric tokens (`1.2.3`, `9.9.9`). The scanner
   skipped them structurally without error, while authorized rows still parsed.
   This proves forbidden values are not decoded merely to be skipped.
3. **Boundary and loader integration.** Exercised `load_authorized_candles`
   with synthetic metadata/hash monkeypatched to a temporary file containing
   forbidden rows immediately before start, at the exclusive end, and after the
   end. Exactly the authorized candles were loaded, validated, and returned;
   forbiddens never reached the parser or `Decimal`.
4. **Forbidden period rejection ordering.** Replaced path resolution, file
   hashing, row iteration, and harness loading with failure traps. Calls for
   `quarantine`, `test_untouched`, `all`, and `full_history` raised `ValueError`
   before any path/hash/loader trap executed via both
   `load_authorized_candles` and `run_authorized_evaluation`.
5. **Malformed timestamps and JSON structure.** Verified malformed `open_time`,
   missing `open_time`, trailing data after the array, trailing comma, invalid
   bare key, truncated JSON, and malformed authorized OHLCV (`NOT_A_DECIMAL`)
   fail safely with `ValueError`.
6. **Structural-key note.** The scanner invokes `json.loads` to decode JSON
   object key tokens and the top-level `open_time` string, because these are
   required for structural classification. Instrumentation confirmed no OHLCV
   value or nested payload is included in those calls.

## Regression tests

In `backend/tests/test_stage3av_independent_audit.py`:

- `test_finding_c_scanner_and_parser_spies_skip_forbidden_ohlcv`
- `test_finding_c_loader_boundaries_and_mixed_period_safety`
- `test_finding_c_forbidden_period_rejected_before_file_or_hash_access`
- `test_finding_c_malformed_json_timestamps_and_authorized_ohlcv_fail`

Existing Stage 3AU Finding C tests and promoted Stage 3AT tests also pass.

## Audit result and remaining risk

- Forbidden-period OHLCV is never parsed, converted, validated, or emitted:
  **verified by synthetic instrumentation**.
- Authorized rows parse correctly and authorized malformed OHLCV is rejected:
  **verified**.
- No residual parsing defect was found. As with any in-process Python harness,
  memory/process-level attackers with direct file access are outside this
  parser-boundary threat model; within the harness contract, Finding C is
  resolved.
