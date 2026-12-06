# Stage 3Z — Candle-Count Verification

## Proposed candle limit: max_candles = 26,280

### Verification (VERIFIED)

| Item | Value |
| --- | --- |
| Expected hourly observations in interval [2021-01-01, 2024-01-01) | 26,280 |
| Stored bars in that interval | 26,266 (14 missing) |
| max_candles recommended | 26,280 |
| Limit applied after interval filtering | VERIFIED (`load_experiment_selection`) |
| Warm-up uses separate budget | VERIFIED |
| Overflow handling | Rejected (`CandleLimitExceeded`), not truncated |
| Manifest records exact consumed population | VERIFIED |

### Safety properties

1. `max_candles` covers the full expected population (26,280).
2. The limit is applied after interval filtering, not before warm-up.
3. Overflow is rejected, not silently truncated (no data loss).
4. The manifest records the exact consumed population (count, first/last open time, duplicate count, consumed fingerprint).
5. Warm-up bars use a separate budget, so the candle limit does not conflate warm-up with measured interval bars.

### Conclusion

`max_candles = 26,280` selects the complete intended interval population without truncation. Overflow is rejected.

Status: RECOMMENDED — NOT APPROVED (pending owner decision C).
