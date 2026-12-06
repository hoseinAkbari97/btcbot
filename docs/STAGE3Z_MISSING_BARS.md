# Stage 3Z — Missing-Bars Verification

## 14 documented missing hourly bars (all UTC, all inside proposed interval)

| # | Missing bar | Gap size | Consecutive with |
|---|---|---|---|
| 1 | 2021-02-11T04:00:00Z | 1 | — |
| 2 | 2021-03-06T02:00:00Z | 1 | — |
| 3 | 2021-04-20T02:00:00Z | 2 | #4 |
| 4 | 2021-04-20T03:00:00Z | 2 | #3 |
| 5 | 2021-04-25T05:00:00Z | 3 | #6, #7 |
| 6 | 2021-04-25T06:00:00Z | 3 | #5, #7 |
| 7 | 2021-04-25T07:00:00Z | 3 | #5, #6 |
| 8 | 2021-08-13T02:00:00Z | 4 | #9–#11 |
| 9 | 2021-08-13T03:00:00Z | 4 | #8, #10, #11 |
| 10 | 2021-08-13T04:00:00Z | 4 | #8, #9, #11 |
| 11 | 2021-08-13T05:00:00Z | 4 | #8–#10 |
| 12 | 2021-09-29T07:00:00Z | 2 | #13 |
| 13 | 2021-09-29T08:00:00Z | 2 | #12 |
| 14 | 2023-03-24T13:00:00Z | 1 | — |

Total missing: 14 bars.
Expected hourly observations in interval [2021-01-01, 2024-01-01): 26,280.
Stored bars in that interval: 26,266 (14 missing).

Verification: all 14 timestamps are inside the proposed measured interval.
No bar is at the interval boundary.
None is in the reserved interval [2024-07-01, 2026-09-01).

Status: VERIFIED — timestamps unchanged from Stage 3X.
