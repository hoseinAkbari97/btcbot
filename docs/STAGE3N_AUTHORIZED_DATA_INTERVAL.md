# Stage 3N — Authorized BTCUSDT Data Interval

## 1. Authoritative Boundaries

| Boundary | Interval | Inclusive/Exclusive | Source |
| --- | --- | --- | --- |
| **Authorized development interval** | `[2021-01-01T00:00:00Z, 2024-07-01T00:00:00Z)` | Half-open `[start, end)` | `docs/STAGE3I_TEMPORAL_VALIDATION_AUDIT.md`, `docs/STAGE3L_FEASIBILITY_AND_COMPATIBILITY.md`, `docs/STAGE3M_OWNER_DECISIONS.md` |
| **Reserved/restricted interval** | `[2024-07-01T00:00:00Z, 2026-09-01T00:00:00Z)` | Half-open `[start, end)` | Same as above; governance records |

## 2. Selected Development-Only BTCUSDT Interval

| Field | Value |
| --- | --- |
| **Selected interval** | `[2021-01-01T00:00:00Z, 2024-01-01T00:00:00Z)` |
| **Timeframe** | `1h` BTCUSDT candles |
| **Data source** | `data/datasets/BTCUSDT-1h-20210101-20260901.json` (manifest-tracked; full file spans reserved interval) |
| **Interval containment** | Fully contained within authorized development interval `[2021-01-01T00:00:00Z, 2024-07-01T00:00:00Z)` |
| **Reserved interval intersection** | None — selected interval ends `2024-01-01T00:00:00Z`, well before reserved start `2024-07-01T00:00:00Z` |
| **Manifest metadata** | 1h data: 49,642 / 49,656 bars, 7 gaps, 14 missing bars (full span); gap locations not verified within this interval |

## 3. Data Source and Timeframe

- **Dataset file**: `backend/data/datasets/BTCUSDT-1h-20210101-20260901.json`
- **Timeframe**: `1h` (declared supported timeframe per `schemas/market_data.py`)
- **Manifest tracking**: Only `manifest.json` is git-tracked; candle JSON files are `.gitignore`d
- **Authorized development interval**: `[2021-01-01T00:00:00Z, 2024-07-01T00:00:00Z)` — per governance records
- **Reserved interval**: `[2024-07-01T00:00:00Z, 2026-09-01T00:00:00Z)` — not decoded, not accessed

## 4. Metadata and Integrity Findings

- **Manifest SHA-256** for 1h entry: `52e9ce9b8924bbcb9ed9c69a25017ec5547f7dce6dc79fd70657d9cc7ea8fe69`
- **Manifest entries** tracked in `backend/data/datasets/manifest.json` (git-ignored candle files; only manifest tracked)
- **Gap analysis**: 7 gaps, 14 missing bars across full span 2021-01-01 to 2026-08-31; gap locations not verified within the proposed `[2021-01-01T00:00:00Z, 2024-01-01T00:00:00Z)` interval
- **Integrity verification**: Performed only on manifest metadata; full-candle-file scan was not performed (would access restricted/reserved data)

## 5. Remaining Limitations

- Gap locations within the proposed development interval cannot be verified without scanning the full dataset file, which spans reserved data
- Data integrity (gap resolution, duplicate handling) for the selected interval remains unverified per the "no restricted data access" constraint
- The selected interval `[2021-01-01T00:00:00Z, 2024-01-01T00:00:00Z)` is inferred from authoritative governance boundary records, not from candle-level inspection

## 6. Explicit Confirmation: No Restricted Data Accessed

**Confirmed:** No restricted or reserved data was accessed, decoded, inspected, or consumed during interval selection. The interval boundaries were determined entirely from authoritative governance documentation (`docs/STAGE3I_TEMPORAL_VALIDATION_AUDIT.md`, `docs/STAGE3L_FEASIBILITY_AND_COMPATIBILITY.md`, `docs/STAGE3M_OWNER_DECISIONS.md`) and manifest metadata that is tracked in git. No candle JSON contents were scanned beyond the manifest-registered metadata.

*Interval selection based on: governance boundary records, manifest metadata, and documented authorization limits. No candle contents were decoded.*