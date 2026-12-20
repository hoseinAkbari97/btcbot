# Stage 3AS — Data Boundary and Safety Audit

**Status:** PASS — NO BOUNDARY OR SAFETY VIOLATIONS  
**Date:** 2026-12-20  
**Stage:** 3AS (harness freeze only)  
**Historical evaluation performed:** NO  
**Quarantine / untouched-test access:** NONE

## 1. Authorized and forbidden calendar splits

| Split | UTC range | Stage 3AS status |
|---|---|---|
| development | `2021-01-01T00:00:00Z` .. `2023-01-01T00:00:00Z` | Authorized split definition; **not loaded/evaluated** |
| validation | `2023-01-01T00:00:00Z` .. `2024-01-01T00:00:00Z` | Authorized split definition; **not loaded/evaluated** |
| quarantine | `2024-01-01T00:00:00Z` .. `2024-07-01T00:00:00Z` | Forbidden; rejected before file access |
| test_untouched | `2024-07-01T00:00:00Z` .. `2026-09-01T00:00:00Z` | Forbidden; rejected before file access |

Only development and validation are recognized by `AUTHORIZED_PERIODS`.
Quarantine and untouched test are explicitly denied by `FORBIDDEN_PERIODS`.
There is no authorization flag, environment override, or code path that enables
either forbidden split.

## 2. Guard ordering and controls

| Control | Implementation | Verification |
|---|---|---|
| Forbidden label rejected before file access | `assert_period_authorized` runs before any loader call; loader also rejects before path resolution | `test_loader_rejects_forbidden_periods_before_any_file_access` monkeypatches path resolution to fail on access |
| Explicit period required | `run_authorized_evaluation(*, period: str, ...)` has no default; two-period entry point names development and validation only | `test_no_default_all_period_entry_point_signature_requires_period` |
| Forbidden entry-point rejection before loading | `run_authorized_evaluation` calls `assert_period_authorized` before `load_authorized_candles` | `test_authorized_entrypoint_rejects_forbidden_before_loading` |
| Candle calendar guard | `assert_candles_authorized` rejects any candle span overlapping forbidden ranges regardless of label, plus wrong labels, empty inputs, and non-UTC boundaries | `test_candle_authorization_rejects_forbidden_ranges_and_wrong_labels`, `test_evaluate_candles_rejects_forbidden_and_bad_primary_cost` |
| Exact split boundaries for authorized labels | `_assert_exact_period` enforces exact start/end and bar counts (4,380 development; 2,190 validation) before candidate execution | Implemented in `harness.py`; no historical invocation performed |
| Test-period authorization disabled | `EvaluationConfig` rejects `test_period_authorization_enabled=True` | `test_config_rejects_relaxation_or_unauthorized_changes` |
| Historical evaluation disabled | `EvaluationConfig` rejects `historical_evaluation_enabled=True`; manifest records false | Same test and manifest |
| No all-period command | No `run_all*` function exists; tests assert absence and required explicit period | `test_no_default_all_period_entry_point_signature_requires_period`, `test_authorized_entrypoint_rejects_forbidden_before_loading` |
| No lookahead | Stage 3AQ signals use completed bars only; harness tests mutation of all future bars and prefix truncation | `test_no_lookahead_signal_is_unchanged_by_future_mutation` |
| Malformed data rejection | Closed-bar, 4h continuity, ordering, duplicate, OHLC, symbol/timeframe, warm-up contract enforced by frozen Stage 3AQ validator plus harness guards | `test_candle_validation_rejects_malformed_and_gapped_synthetic_inputs` |

## 3. Dataset access audit

The only Stage 3AS access to
`backend/data/datasets/BTCUSDT-4h-20210101-20260901.json` is byte-level
SHA-256 hashing for metadata and the reproducibility manifest.

| Field | Observed / recorded |
|---|---|
| Size | 5,455,039 bytes |
| Actual SHA-256 | `35455c60128b536cfb44bdad0228655659aee0a916deda4f0a3eb30ccc24d0aa` |
| Expected SHA-256 | `35455c60128b536cfb44bdad0228655659aee0a916deda4f0a3eb30ccc24d0aa` |
| Match | true |
| Expected fingerprint | `eceb7971a62d7101` |
| Manifest bars / gap count | 12,414 / 0 |
| OHLCV rows loaded or parsed | false |

`dataset_metadata` reads the dataset file manifest entry and file hash only.
It does not call `json.loads` on the dataset. `load_authorized_candles` exists
only as a future Stage 3AT loader with explicit-period guards and pinned
SHA-256 enforcement; nothing in Stage 3AS or its tests invokes it on the
historical dataset.

## 4. Execution safety and isolation

- **Workers:** configuration requires exactly one worker; tests were run
  single-process.
- **Memory:** target <= 4 GB, hard limit <= 6 GB. Measured single-worker
  combined test peak RSS was 78,688 KiB (~77 MiB).
- **Docker/dependencies:** no Docker build, no dependency change, no service
  startup.
- **State safety:** no production, DEMO, LIVE, database, registry, dataset
  mutate/delete, or scheduled-task change. The candidate and harness are absent
  from `default_registry`.
- **Scope isolation:** diff from `b08516d5bfee9591f65fa395e4553abc65f514dc` to
  implementation commit `7b146bd7bf372db2dcf84ae08aba44cd9238e736` over
  protected Stage 3AP/3AL/3AM/3AQ/3AR artifacts, their tests, and dataset files
  is empty. Only files under Stage 3AS package, its test, and Stage 3AS
  documentation were added.
- **Determinism:** no wall-clock, network, or unseeded randomness in
  evaluation; bootstrap uses fixed seed 20240101 and 10,000 resamples.
  Hash-seed runs (`PYTHONHASHSEED=1` and `999`) both passed 68/68.

## 5. Residual boundary notes

1. `load_authorized_candles` is a future-use loader. It rejects forbidden
   periods before file/path/hash access and verifies the pinned dataset hash
   before parsing. It is intentionally unused in Stage 3AS; invoking it for
   development or validation would constitute historical data loading and is
   deferred to separately authorized Stage 3AT.
2. No historical fingerprint recomputation was performed because that requires
   loading rows. The fingerprint is recorded as expected frozen metadata from
   the Stage 3AP preregistration and dataset manifest, while file identity is
   independently confirmed by SHA-256.
3. Passing this audit establishes boundary and safety compliance of the frozen
   harness only. It does not authorize Stage 3AT or any historical evaluation.
