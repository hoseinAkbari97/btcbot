# Stage 3AC — Registration Persistence Root Cause

**Version:** 3AC.0 — 2026-12-07 — STATUS: NOT READY

## 1. Baseline

| Item | Value |
|------|-------|
| Branch | `main` |
| HEAD | `7c4932a804ca36dcf27134da7507d3d88d1a1c5b` (`non-commited`) |
| origin/main | `7c4932a804ca36dcf27134da7507d3d88d1a1c5b` (identical) |
| Expected HEAD (task) | `13fc8c4` |
| Discrepancy | HEAD is one commit ahead of `13fc8c4`: `7c4932a` contains 59 file changes. |
| Working tree | clean |
| Stash | `stash@{0}: On main: diag` (research changes, untouched) |

The 59 modifications referenced by Stage 3AB are committed in `7c4932a`, not uncommitted. No reset/clean/checkout was performed.

## 2. Database identity (no secrets)

- Host: `localhost:5433` (container `support-agent-db-1`, image `pgvector/pgvector:pg17`)
- Database: `btcbot`, user `btcbot`
- PostgreSQL 17.11
- Migration revision: `20261206_0013`

## 3. Observed database state

| Table | Rows |
|-------|------|
| hypotheses | 1 |
| hypothesis_versions | 1 |
| experiments | 0 |
| candles (1h) | 30634 |
| data_sources | 2 (`src_3v_dev_batch`, `dataset_file:BTCUSDT-1h-...`) |
| data_quality_reports | 1 |
| backtest_runs | 0 |
| evaluation_reports | 0 |
| run_manifests | 0 |

Hypothesis record:
- `hypothesis_id`: `hy_ccb32310a696440aba1789a651afb8f1`
- `current_version`: 1
- `status`: `draft`
- `latest_fingerprint`: `ccb32310a696440aba1789a651afb8f1062cb9d1cad873378ed7a1744cad8868`

## 4. Root cause analysis

### 4.1 Code path

`POST /api/v1/experiments/register` → `ExperimentOrchestrationService.register()` →
`ExperimentRepository.save()` (flush) → route `_reject_if_failed()` calls `session.commit()`.

Persistence mechanism itself works: a flushed row commits and survives a new session (verified
by direct service call and read-back in a separate session).

### 4.2 Why no experiment row exists

`register()` requires `resolve_ingestion_identity()`, which requires the pinned
`DataQualityReport.passed == True`. The imported development dataset contains 14
missing bars (7 gaps), so the import set `passed = False` (reconciliation status
`passed_with_gaps`). Therefore every registration attempt fails at the `data`
stage with:

> `pinned ingestion report did not pass quality checks`

No experiment row is created. The previous Stage 3AA claim of a registered
experiment (`bdf9c959-b348-4d55-9cc3-b3d0cbb1f50c`) is not supported by the
database. The reported ID was never persisted (never created), not lost to a
rollback or a different database.

### 4.3 Evidence

- `experiments` table: 0 rows.
- All ~92 verification scripts queried `WHERE id = 'bdf9c959-...'` and printed
  "not found" while exiting 0 (no assertion).
- `DataQualityReport.passed = False` for the only reconciled import.
- Direct registration attempt returned `REJECTED` / `data` / `pinned ingestion report did not pass quality checks`.

### 4.4 Not a transaction defect

The repository uses flush + route commit consistently. SQLite integration tests
pass for registration persistence and idempotency. The failure is a data-readiness
gate, not a session/transaction bug.

## 5. Conclusion

Root cause: **incorrectly reported by the previous agent**. Registration could not
succeed under the current gap policy because the development dataset has 14
missing bars and the ingestion report is therefore `passed=False`. No code defect
in the persistence path was found; no code change was made. Decision E remains
NOT APPROVED. No backtest was executed.
