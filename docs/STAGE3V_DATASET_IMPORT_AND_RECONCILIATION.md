# Stage 3V — Dataset Import and Reconciliation

**STATUS: IMPORTED AND RECONCILED — DEVELOPMENT INTERVAL ONLY — EXPERIMENT NOT AUTHORIZED**

This document records the controlled import of the approved BTCUSDT dataset
into the dedicated btcbot PostgreSQL database, the reconciliation between the
source file and the stored rows, and the exact evidence produced. It does not
authorize hypothesis creation, experiment registration, or any backtest.

---

## 1. Source identity

| Item | Value |
| --- | --- |
| File | `backend/data/datasets/BTCUSDT-1h-20210101-20260901.json` |
| Size | 21,653,180 bytes |
| Tracked manifest | `backend/data/datasets/manifest.json` (1h entry) |
| Documented SHA-256 | `52e9ce9b8924bbcb9ed9c69a25017ec5547f7dce6dc79fd70657d9cc7ea8fe69` |
| Recomputed SHA-256 | `52e9ce9b8924bbcb9ed9c69a25017ec5547f7dce6dc79fd70657d9cc7ea8fe69` |
| Match | **exact** |
| Symbol / timeframe | `BTCUSDT` / `1h` |
| Full file coverage (manifest) | 2021-01-01T00:00:00Z – 2026-08-31T23:59:59.999Z |
| Recorded gaps (full file) | 7 gaps, 14 missing bars |

The whole-file SHA-256 is a **file identity** check. It was computed once for
that purpose; no reserved-interval record was decoded, validated, fingerprinted,
or imported. The development-window reader stops at the first record at or after
`2024-07-01T00:00:00Z` and reads only that record's `open_time` token to
recognise the boundary.

---

## 2. Authorized interval processed

| Item | Value |
| --- | --- |
| Policy version | `3u.1` |
| Development interval | `[2021-01-01T00:00:00Z, 2024-07-01T00:00:00Z)` |
| Imported interval | `[2021-01-01T00:00:00Z, 2024-07-01T00:00:00Z)` |
| Reserved rows stored | **0** |
| Policy evaluated before reading | yes — an interval crossing the boundary is refused before the file is opened |

The proposed experiment interval `[2021-01-01T00:00:00Z, 2024-01-01T00:00:00Z)`
is fully contained in the imported population.

---

## 3. PostgreSQL target and migration

| Item | Value |
| --- | --- |
| Service | existing `postgres` service in `docker-compose.yml` |
| Container | `btcbot-postgres-1` |
| Image | `postgres:16-alpine` |
| Endpoint | `localhost:5432` |
| Database / user | `btcbot` / `btcbot` (verified with `current_database(), current_user`) |
| Pre-migration tables | 0 (fresh volume; no prior btcbot database existed) |
| Code head before | none — single head `20261206_0013` |
| Applied revision | `20261206_0013` (includes `20261206_0012`) |
| Verified revision | `20261206_0013` |
| Unexpected branch or drift | none |
| Destructive action | none (no volume reset, drop, or overwrite) |

The empty target is why no existing candle population could be overwritten. The
additive migrations ran once each; `alembic current` and
`alembic_version.version_num` both report `20261206_0013`.

---

## 4. Ingestion batch identity

The import writes only to a dedicated source, never to a provider source:

| Item | Value |
| --- | --- |
| Source name | `dataset_file:BTCUSDT-1h-20210101-20260901.json` |
| Source ID | `40170187-3205-4609-819e-4b02ad467a7c` |
| Source type | `dataset_file` |
| First ingestion ID | `4dc31910-9e3a-44df-b396-ba2f4348c13e` |
| Idempotency re-run ID | `77955dfa-c43c-4641-aeed-0e70cffe8178` |
| Importer version | `3v.1` |
| Fingerprint version | `3h.1` |
| Import kind | `dataset_file` |
| Dataset file SHA-256 on report | `52e9ce9b…8fe69` |

Each import is a new immutable quality report. The source is reused only when
the file SHA-256 matches; a changed file is refused. The importer also refuses
to write into a source that already holds rows outside the requested window, so
two windows cannot silently mix.

---

## 5. Record counts and fingerprints

| Item | Value |
| --- | --- |
| Expected hourly bars in development | 30,648 |
| Observed / stored rows | **30,634** |
| Missing intervals | **14** |
| Duplicate open times | 0 |
| First open time | `2021-01-01T00:00:00Z` |
| Last open time | `2024-06-30T23:00:00Z` |
| Source-population fingerprint (`3h.1`) | `4686678701372973a2a20640e8dc4b4dacc5d03e3381560d79928ea11945d98f` |
| Fingerprint rebuilt from PostgreSQL | `4686678701372973a2a20640e8dc4b4dacc5d03e3381560d79928ea11945d98f` |
| Reconciliation | **passed** — count, first/last time and fingerprint identical, 0 mismatches |
| Report status | `passed_with_gaps` (`passed = false` because 14 bars are absent) |

Independent, read-only PostgreSQL digest over all stored rows (not the
application fingerprint):

```text
rows=30634  distinct_open_times=30634
md5(string_agg(all fields, order by open_time)) = 05447e9018af5102ffd8ed9f303e442e
```

The same digest was recomputed after the idempotent second import and was
unchanged, with the row count still 30,634. Re-importing did not duplicate,
rewrite or reorder any candle.

---

## 6. Data-quality exceptions

All 14 missing bars fall inside the development interval and inside the proposed
experiment interval. The reserved interval contains no imported row.

| Gap (previous bar → next bar) | Missing bars |
| --- | --- |
| 2021-02-11T03:00Z → 2021-02-11T05:00Z | 1 |
| 2021-03-06T01:00Z → 2021-03-06T03:00Z | 1 |
| 2021-04-20T01:00Z → 2021-04-20T04:00Z | 2 |
| 2021-04-25T04:00Z → 2021-04-25T08:00Z | 3 |
| 2021-08-13T01:00Z → 2021-08-13T06:00Z | 4 |
| 2021-09-29T06:00Z → 2021-09-29T09:00Z | 2 |
| 2023-03-24T12:00Z → 2023-03-24T14:00Z | 1 |

These match the manifest's recorded 7 gaps / 14 bars. Stage 3V does **not**
decide whether they are legitimate exchange outages. No candle was filled,
interpolated, or removed. The Stage 3U preflight blocks the proposed experiment
until an explicit gap policy exists (see the acceptance document).

The proposed experiment window therefore contains **26,266** stored hourly
observations, not 26,280. Selecting it with `max_candles=26280` returns exactly
those rows; the preflight then fails with:

```text
PreflightError: selection is missing 1 expected candle interval(s)
```

---

## 7. Architecture and data flow

```text
dataset file (one-line JSON array)
        │  sha256_file (identity only)
        ▼
DatasetWindowReader ── stops at first open_time >= end
        │  decodes only in-window records, verifies order/duplicates/gaps
        ▼
import_dataset_file ── policy gate → dedicated DataSource → batched upserts
        │                (bounded batches; fingerprint built while streaming)
        ▼
DataQualityReport (pending, passed=false)
        │
        ▼
reconcile_candle_population ── streams stored rows for the pinned source
        │                       rebuilds fingerprint in bounded batches
        ▼
report → reconciliation_status = passed | passed_with_gaps | failed
```

* The fingerprint is computed from the exact `CandleData` records the importer
  accepted and is recomputed from the stored rows with the same canonical
  builder (`3h.1`).
* Memory stays bounded: the reader yields one record at a time and the importer
  writes batches of 1,000. Reconciliation streams the stored rows.
* A report is never created as passed. It starts `pending`/`passed=false` and is
  promoted only after reconciliation reproduces the source fingerprint.

---

## 8. Resource usage

| Run | Wall clock | Peak RSS |
| --- | --- | --- |
| Import (30,634 rows) | 23.2 s | 90 MB |
| Idempotent re-import | 21.8 s | 90 MB |

Single worker, batched writes, no unbounded candle list. Database size after
import: 37 MB.

---

## 9. Exact commands

```text
docker compose up -d postgres
docker compose ps postgres
docker compose exec -T postgres psql -U btcbot -d btcbot \
  -tAc "select current_database(), current_user;"
cd backend && ../.venv/bin/alembic heads
cd backend && ../.venv/bin/alembic upgrade head
cd backend && ../.venv/bin/alembic current

cd backend && ../.venv/bin/python scripts/import_dataset.py \
  --dataset data/datasets/BTCUSDT-1h-20210101-20260901.json \
  --expected-sha256 52e9ce9b8924bbcb9ed9c69a25017ec5547f7dce6dc79fd70657d9cc7ea8fe69 \
  --start 2021-01-01T00:00:00Z \
  --end 2024-07-01T00:00:00Z
```

---

## 10. Remaining limitations

1. **Gap policy is not decided.** The 14 missing bars block the Stage 3U
   preflight. The owner must document whether these are legitimate outages and
   how a run may proceed, or choose a research window without gaps.
2. **Report `passed` is false.** Because 14 bars are absent, the pinned ingestion
   cannot currently satisfy `resolve_ingestion_identity`; the experiment path
   refuses it before loading candles.
3. **Warm-up cannot be added at the start of development.** With
   `start=2021-01-01T00:00:00Z`, any `warmup_bars > 0` begins before the
   authorized development bound and is refused (`DataPolicyError`). The
   proposed configuration must either use `warmup_bars=0` (the strategy warms up
   for its first 20 in-window bars) or the owner must authorize a later start.
4. **Only the 1h file was imported.** The 5m, 15m and 4h files remain unimported.
5. **Reconciliation covers row content, not exchange truth.** Matching
   fingerprints prove the database matches the file; they do not prove the file
   matches what Binance published.
6. **Runtime-only evidence.** The import and migration were performed against
   this local PostgreSQL instance. No production database was touched.
