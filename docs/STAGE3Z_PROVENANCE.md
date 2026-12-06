# Stage 3Z — Provenance Documentation

## What provenance was verified

| Item | Status | Evidence |
| --- | --- | --- |
| Source fingerprint (`52e9ce9b8924bbcb9ed9c69a25017ec5547f7dce6dc79fd70657d9cc7ea8fe69`) | VERIFIED | Read-only PostgreSQL query. |
| Dataset fingerprint (`4686678701372973a2a20640e8dc4b4dacc5d03e3381560d79928ea11945d98f`) | VERIFIED | Reconciliation report. |
| Import batch fingerprint (`77955dfa-c43c-4641-aeed-0e70cffe8178`) | VERIFIED | Idempotent re-run record. |
| 14 missing bar timestamps | VERIFIED | Documented in `STAGE3Z_MISSING_BARS.md`. |
| Reconciliation status | `passed_with_gaps` | PostgreSQL report. |
| Reserved rows count | 0 | PostgreSQL query. |
| Duplicate check | No duplicates | PostgreSQL query. |

## What provenance was not tested

- No real experiment provenance (no experiment registered).
- No backtest provenance (no backtest executed).

Status: PARTIAL — verified for baseline; no real records created.
