# Stage 3BB — Forbidden Data Boundary Audit

## Confirmation

The Stage 3BB independent audit respected the forbidden data boundary
throughout.

- Historical OHLCV rows loaded for evaluation: **0**
- Historical candidate evaluations / backtests run: **0**
- Development/validation evaluation run: **false**
- Quarantine (2024 H1) accessed: **false**
- Untouched test data (2024-07-01+) accessed: **false**
- Historical evaluation commands invoked: **none**
- Frozen specifications, candidate logic, configuration modified: **none**
- Docker/database/production/DEMO/LIVE modified: **false**

## How the boundary was respected

1. **Source inspection only:** audit evidence comes from reading
   `backend/app/services/backtest/stage3as/*.py`, config/data modules, and
   prior reports.
2. **Fresh synthetic fixtures only:** all audit tests use
   `backend/tests/_stage3bb_independent_fixtures.py`, which generates candles
   from closed-form arithmetic on synthetic price paths starting at the frozen
   split start. It imports production code only to produce positive-control
   artifacts from those synthetic candles. It does not import any Stage 3BA
   fixture helper.
3. **No dataset loader calls in audit paths:** the test
   `test_stage3bb_forbidden_boundary_synthetic_paths_never_read_dataset`
   monkeypatches `stage3as_data.file_sha256`, `_iter_dataset_rows`, and
   `dataset_metadata` to raise on any call, then runs
   `validate_source_artifact` and `evaluate_candles` on synthetic data. Both
   succeed, proving the synthetic validation/evaluation path performs no
   historical dataset read.
4. **Forbidden inputs rejected before access:**
   - `test_stage3bb_previous_forbidden_periods_rejected_before_file_access`
     monkeypatches `file_sha256` to raise and confirms `quarantine`,
     `test_untouched`, unknown, and empty period labels are rejected before any
     file/hash read, and an unpinned dataset path is rejected.
   - `test_stage3bb_previous_unauthorized_ranges_and_synthetic_overlap_rejected`
     confirms forbidden/outside ranges, naive timestamps, and synthetic candles
     overlapping 2024-01-01 or 2024-07-01 are rejected under every label.
5. **No historical artifact loaded:** the only JSON roundtrip in the suite is
   an in-memory serialization of a synthetic artifact
   (`test_stage3bb_f1_nonfinite_survives_json_roundtrip_but_is_rejected`,
   `test_stage3bb_f4_canonical_decimal_and_serialization_edges`). No pin
   dataset file or historical artifact was opened.

## Excluded suite

`backend/tests/test_stage3q_operational_invariants.py` was excluded for the
same documented reason as prior stages: it is an unrelated
Docker/PostgreSQL operational-environment test. It does not exercise Stage 3
harness code and was not modified.

## Statement

Stage 3BB performed only read-only source/document inspection and
deterministic synthetic fixture execution. No historical OHLCV row was
loaded, parsed, or evaluated; no historical backtest or candidate evaluation
was run; quarantine and untouched-test data were never accessed.
