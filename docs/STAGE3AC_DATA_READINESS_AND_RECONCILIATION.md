# Stage 3AC — Data Readiness and Reconciliation

**Version:** 3AC.0 — 2026-12-07 — STATUS: BLOCKED

## 1. Authorized intervals

- Development: `[2021-01-01T00:00:00Z, 2024-07-01T00:00:00Z)`
- Reserved: `[2024-07-01T00:00:00Z, 2026-09-01T00:00:00Z)`
- Data policy: `3u.1`
- Proposed experiment interval: `[2021-01-01T00:00:00Z, 2024-01-01T00:00:00Z)`

## 2. Dataset file

- File: `backend/data/datasets/BTCUSDT-1h-20210101-20260901.json`
- SHA-256: `52e9ce9b8924bbcb9ed9c69a25017ec5547f7dce6dc79fd70657d9cc7ea8fe69`
- Matches documented manifest: yes.

## 3. Controlled re-import (development interval only)

Command:

```
cd backend
python scripts/import_dataset.py \
  --dataset data/datasets/BTCUSDT-1h-20210101-20260901.json \
  --expected-sha256 52e9ce9b8924bbcb9ed9c69a25017ec5547f7dce6dc79fd70657d9cc7ea8fe69 \
  --start 2021-01-01T00:00:00Z --end 2024-07-01T00:00:00Z
```

Result:
- `source_id`: `37ce6536-8c0b-48ee-bfd4-efb661f924de`
- `ingestion_id`: `67a80258-f3c4-4221-ab7b-d183ab00dc29`
- `candle_count`: 30634
- `missing_intervals`: 14
- `content_fingerprint`: `4029b14a539af8c583f9f4c28b3add84a5afc744035feedffeb1828234469611`
- `reconciliation_status`: `passed_with_gaps`
- `passed`: `False`

## 4. Candle readiness findings

- 30634 hourly candles stored in `[2021-01-01, 2024-07-01)`.
- 14 missing bars in 7 gaps (matches Stage 3AA documented gaps).
- No duplicate open times.
- No reserved data: max open time `2024-06-30T23:00:00Z`.
- Gap policy (`no_missing_intervals`) is unchanged and enforced.

## 5. 14 documented gaps (preserved)

1. 2021-02-11T04:00 (1)
2. 2021-03-06T02:00 (1)
3. 2021-04-20T02:00–03:00 (2)
4. 2021-04-25T05:00–07:00 (3)
5. 2021-08-13T02:00–05:00 (4)
6. 2021-09-29T07:00–08:00 (2)
7. 2023-03-24T13:00 (1)

Total: 14 missing bars. No fabrication or interpolation was performed.

## 6. Blocker

The ingestion report is `passed=False` because of the 14 gaps. `resolve_ingestion_identity`
requires `passed=True`, so experiment registration cannot succeed without either
filling the gaps (not authorized) or weakening the gap policy (not authorized).

Therefore the experiment remains **unregistered**. This is a fail-closed outcome,
not a forced success.
