# Stage 3AT Period Isolation Audit

## Authorized calendar boundaries (frozen Stage 3AP)

| Label | Start UTC | End exclusive UTC | Status |
|---|---|---|---|
| development | 2021-01-01T00:00Z | 2023-01-01T00:00Z | authorized for separately approved evaluation |
| validation | 2023-01-01T00:00Z | 2024-01-01T00:00Z | authorized for separately approved evaluation |
| quarantine | 2024-01-01T00:00Z | 2024-07-01T00:00Z | forbidden |
| test_untouched | 2024-07-01T00:00Z | 2026-09-01T00:00Z | forbidden |

Expected bar counts pinned by Stage 3AS: development 4,380 bars, validation
2,190 bars. `AUTHORIZED_PERIODS = {development, validation}`,
`FORBIDDEN_PERIODS = {quarantine, test_untouched}`.

## Boundary checks independently exercised

| Check | Result | Evidence |
|---|---|---|
| Reject forbidden period labels `quarantine`, `test_untouched`, `all`, `full_history` | VERIFIED | `assert_period_authorized` raises `ValueError`; `evaluate_candles(..., period_label="quarantine")` raises before candidate execution |
| Reject unknown period label | VERIFIED | `assert_period_authorized` raises |
| Reject range overlapping quarantine boundary | VERIFIED | Synthetic `assert_range_authorized(2023-12-31T20Z, 2024-01-01T04Z)` raises |
| Reject naive/non-UTC range timestamps | VERIFIED | Naive datetimes raise |
| Reject range outside authorized development/validation envelope | VERIFIED | Range starting before development or ending after validation raises |
| Reject candles overlapping forbidden calendar dates | VERIFIED | Full shifted synthetic candle list in 2024 raises `forbidden` in `assert_candles_authorized` and `evaluate_candles` |
| Synthetic fixture cannot masquerade as forbidden range | VERIFIED | Synthetic label with 2024 dates ends at forbidden overlap check; synthetic fixture at 2021 dates accepted |
| Authorized label must cover exact split boundary and bar count | VERIFIED | `_assert_exact_period` checks start, end, length; loader also checks boundary coverage and expected bar count |
| Forbidden label rejected before hash/file access in `run_authorized_evaluation`/`load_authorized_candles` | VERIFIED (label path) | `assert_period_authorized` runs before path resolution, existence check, and SHA-256 in loader |
| Forbidden rows never constructed as candles or evaluated | VERIFIED | Loader filters by `start <= open_time < end_exclusive` before constructing `CandleData` and link validation |
| Forbidden OHLCV values never read/parsed for skipped rows | **FAIL / FINDING C** | Loader calls `json.loads(actual_path.read_text())` for the whole file before per-row filtering, contradicting docstring claim |
| Period pair combination enforces exact adjacency | VERIFIED | `combine_period_results` requires development end_exclusive == validation start; overlap/gap rejected |
| Combined artifact rejects wrong labels, preregistration hash, config hash, invalid decision | VERIFIED | Explicit checks in `combine_period_results` |
| Pooled combined accounting reconciles to chained source final equity | VERIFIED (synthetic pair) | Combined two synthetic periods: development final * validation final / 1000 equals pooled final; pooled monetary reconciles true; ledger audit ok |
| Combined sample cannot PASS below floor | PARTIAL / FINDING B | Actual combined one-trade fixtures produce INCONCLUSIVE; public `SampleSize` override can force G2 PASS |
| No historical dataset/DB/service mutation during audit | VERIFIED | Dataset metadata not loaded; no database/service/Docker operation; working tree only audit/test files |

## Finding C detail

`load_authorized_candles` validates the pinned path and full-file SHA-256 first,
then executes:

```python
rows: Any = json.loads(actual_path.read_text())
```

before the loop that checks each row's `open_time` and skips out-of-scope rows.
The filtering *does* prevent forbidden candle construction and forbidden
candidate evaluation, and an explicitly forbidden `period` label is rejected
before any file access. However, the complete JSON parse materializes
quarantine and untouched-test OHLCV values in memory, so the docstring statement
"skipped after reading only their timestamp metadata (never their OHLCV values)"
is not true as written. This is a boundary-contract defect that must be corrected
or formally re-approved before any authorized historical load is performed.

Stage 3AT did not call this loader and did not access any historical dataset row.
The defect was identified by source inspection and encoded as a strict xfail
regression test that inspects the loader source; no forbidden file was opened.

## Period isolation conclusion

All label/range/calendar isolation checks that run before data processing are
correct, and no forbidden candle is constructed or evaluated. The loader's
whole-file JSON parse (Finding C) and the public sample-size override (Finding B)
prevent an unconditional PASS. Both are isolated harness defects requiring a
separately authorized correction and re-freeze; no Stage 3AP period boundary or
economic assumption needs amendment.
