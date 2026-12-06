# Stage 3U — Data-Integrity Implementation

**STATUS: IMPLEMENTATION — SYNTHETIC FIXTURES ONLY — NO MARKET DATA — NO AUTHORIZATION**

This document records the Stage 3U implementation of fail-closed data-integrity
controls for the research experiment path. It maps each Stage 3T finding to the
code that now enforces it, lists the schema change, and states exactly what the
synthetic tests do and do not prove.

Stage 3U did not read market data, connect to PostgreSQL, apply a migration to a
persistent database, start or stop a service, create a hypothesis or experiment,
register or execute anything, run validation or OOS, change an approved research
assumption, weaken authorization, or enable trading.

---

## 1. Purpose

Stage 3T concluded `NOT READY`: the experiment path could not prove *before
execution* that it would consume a precisely identified, complete, ordered and
in-window candle population. Stage 3U changes the path so that it now refuses to
run unless all of the following hold:

1. one explicit `source_id` is pinned;
2. one explicit `ingestion_id` names a passing quality report with a canonical
   content fingerprint and verified coverage of the requested interval;
3. the requested interval and any declared warm-up prefix are inside the
   authorized development interval;
4. the interval is filtered before any row limit is applied;
5. an oversized interval is rejected rather than silently truncated;
6. every selected bar is from the pinned source, is closed, is in strict
   chronological order, and has no duplicate or missing open time;
7. warm-up is an explicit, separately counted prefix;
8. the actual consumed rows have a canonical fingerprint;
9. the policy version, checked interval, ingestion identity and preflight report
   are frozen in the run manifest.

Any failure above produces a rejected experiment record and the runner is never
invoked.

---

## 2. Files and Responsibilities

| File | Responsibility |
| --- | --- |
| `backend/app/services/data_integrity/policy.py` | Versioned development/reserved bounds and interval checks; `policy=None` fails closed. |
| `backend/app/services/data_integrity/preflight.py` | Validates a loaded selection: source, symbol, timeframe, closed bars, order, duplicates, gaps, exact warm-up prefix, expected counts, limit and canonical fingerprint. |
| `backend/app/services/provenance/source.py` | Resolves the pinned source and ingestion report; refuses missing, disabled, foreign, failed, unfingerprinted, version-mismatched or under-covering reports. |
| `backend/app/services/backtest/runner.py` | `load_experiment_selection` filters the interval first, requests `limit + 1`, rejects overflow, and counts warm-up separately. |
| `backend/app/repositories/market_data.py` | `list_candles_ascending` returns the earliest bounded rows in deterministic order for the experiment path. |
| `backend/app/models/market_data.py` | `DataQualityReport` gains null-tolerant ingestion identity fields. |
| `backend/alembic/versions/20261206_0012_ingestion_identity.py` | One additive, SQLite-compatible migration for those fields. |
| `backend/app/services/market_data/ingestion.py` | Fingerprints the accepted ingestion population; records `import_kind="provider"` and leaves the dataset-file hash null. |
| `backend/app/schemas/experiment.py` | Adds `source_id`, `ingestion_id`, `warmup_bars` to the frozen experiment definition. |
| `backend/app/services/experiment/service.py` | Enforces gate order, resolves identity, loads and preflights, and records the facts in the manifest. |

The legacy `load_candle_selection` helper remains for non-experiment callers
(backtest API, CLI, provenance tests). It is no longer referenced by the
experiment service; a regression test asserts that.

---

## 3. Gate Order on the Experiment Path

`ExperimentOrchestrationService.submit` now applies these gates in order:

| # | Gate | Failure stage | Effect |
| --- | --- | --- | --- |
| 0 | Hypothesis binding resolution | `hypothesis` | Reject; no candle read |
| 1 | Versioned interval policy, including warm-up | `policy` | Reject; no candle read |
| 2 | Required `source_id` and `ingestion_id` | `data` | Reject; no runner |
| 3 | Ingestion identity resolution | `data` | Reject; no runner |
| 4 | Strict interval-first candle selection | `data` | Reject; no runner |
| 5 | Fail-closed preflight | `data` | Reject; no runner |
| 6 | Strategy registration and capability check | `validation` / `capability` | Reject; no runner |
| 7 | Runner execution | `backtest` | Fail; no evaluation |
| 8 | Manifest creation | `manifest` | Fail; run preserved |
| 9 | Evaluation | `evaluation` | Fail; run preserved |

The policy gate is deliberately before identity resolution. A request that both
crosses the reserved boundary and omits a source is rejected for the boundary
reason, so a missing identity cannot mask a governance violation.

### 3.1 Policy values and version

`DATA_POLICY_VERSION = "3u.1"` records the currently enforced bounds:

| Interval | Start (inclusive) | End (exclusive) |
| --- | --- | --- |
| Development | `2021-01-01T00:00:00Z` | `2024-07-01T00:00:00Z` |
| Reserved | `2024-07-01T00:00:00Z` | `2026-09-01T00:00:00Z` |

These restate the bounds already recorded in the repository's research split
documentation. They are not a new research decision. A request outside
development, or with a warm-up prefix that starts before
`2021-01-01T00:00:00Z`, is rejected. Missing policy is a failure, never an
unrestricted default.

### 3.2 Warm-up semantics

`warmup_bars` defaults to `0`. When non-zero, the loader includes exactly that
many bars immediately before `start`, reads them from the same pinned source,
and counts them separately from `max_candles`. The preflight requires the
warm-up to be an exact contiguous prefix. The strategy's needs are **not**
inferred: the caller must declare the value, and the owner still has to approve
it for the proposed experiment.

### 3.3 Limit semantics

The experiment loader:

1. applies `[warmup_start, end)` to the query;
2. requests `warmup_bars + max_candles + 1` rows in ascending order;
3. rejects the request if more than `warmup_bars + max_candles` rows exist;
4. never returns the newest subset of a larger window.

The preflight independently derives the expected evaluation count from the
timeframe and rejects any mismatch. The manifest records `max_candles`,
`warmup_bars`, `warmup_count`, `evaluation_count`, `expected_total_count`,
`observed_total_count`, the first/last open time, duplicate count and the
consumed fingerprint.

---

## 4. Ingestion Identity and Schema Change

`DataQualityReport` gains four nullable columns:

| Column | Meaning |
| --- | --- |
| `content_fingerprint` | Canonical fingerprint of the accepted ingestion population. |
| `fingerprint_version` | Version of the canonical builder (`3h.1`). |
| `dataset_file_sha256` | SHA-256 of a named dataset file, only when that file was actually imported. |
| `import_kind` | `provider` for a provider pull; null for historical unknowns. |

Historical rows keep null identity. Null means **unknown**, never "matches".
Provider ingestion records a fingerprint but leaves `dataset_file_sha256` null,
because a provider pull is not a named dataset-file import. No importer for the
recorded dataset JSON exists in this stage, so the recorded file hash is not
linked to PostgreSQL rows.

The migration is additive and SQLite-compatible. It has `upgrade()` and
`downgrade()`; tests build a fresh database, upgrade an existing one, preserve a
historical row, and downgrade to the previous revision.

---

## 5. Manifest Record

A successful Stage 3U run adds `market.data_integrity` to the frozen manifest:

```json
{
  "market": {
    "data_integrity": {
      "policy": {"version": "3u.1", "development_start": "...", "...": "..."},
      "ingestion": {"ingestion_id": "...", "source_id": "...", "content_fingerprint": "...", "...": "..."},
      "preflight": {"status": "passed", "max_candles": 0, "observed_total_count": 0, "...": "..."}
    }
  }
}
```

The manifest therefore distinguishes:

- the **ingestion population fingerprint** (the whole accepted batch);
- the **consumed dataset fingerprint** (`dataset.fingerprint`, the exact rows the
  engine saw);
- the **policy version and bounds** that were enforced;
- the **preflight counts** that were actually observed.

They are only expected to be equal for a run that consumes the entire ingestion
batch. The manifest does not claim they are equal otherwise.

---

## 6. Test Groups

All tests use synthetic fixtures and an in-memory SQLite database. No test reads
market data or PostgreSQL.

| Group | File | What it proves |
| --- | --- | --- |
| Reserved boundary | `tests/test_data_policy.py` | Accepts development, rejects crossing/early intervals and warm-up, refuses a missing policy, refuses naive timestamps. |
| Source identity | `tests/test_provenance_source_identity.py` | Requires source + passing ingestion report, matching symbol/timeframe, fingerprint and version; rejects foreign, failed, unfingerprinted and under-covering reports. |
| Candle selection | `tests/test_data_integrity_selection.py` | Interval is filtered before the limit; overflow is rejected; exact fit is accepted; warm-up is separate; only the pinned source is read. |
| Integrity preflight | `tests/test_data_integrity_preflight.py` | Rejects gaps, truncation, duplicates, disorder, open bars, foreign sources, count mismatch and misaligned intervals; accepts a clean contiguous selection. |
| Execution integration | `tests/test_experiment_data_integrity.py` | Missing identity, failed identity, boundary crossing, gaps and overflow reject before the runner; a successful run records policy/ingestion/preflight; explicit warm-up is loaded and counted. |
| Migration | `tests/test_migrations.py` | Fresh head, upgrade from `20261201_0011`, historical nulls, downgrade, single head, no schema drift. |
| Existing experiment flow | `tests/test_experiment_pipeline.py`, `test_experiment_curves.py`, `test_experiment_hypothesis_binding.py`, `test_verification_api.py` | The existing synthetic workflow still completes with the new required source/ingestion fields. |
| Ingestion fingerprint | `tests/test_ingestion.py` | Accepted provider rows receive a canonical fingerprint; dataset-file hash stays null. |

Actual commands and results are recorded in
`docs/STAGE3U_FINAL_ACCEPTANCE.md`.

---

## 7. Non-Claims

Stage 3U does **not** claim any of the following:

- that PostgreSQL contains the recorded dataset file's rows;
- that the proposed `BTCUSDT` `1h` interval is complete or gap-free in
  PostgreSQL;
- that the recorded file SHA-256, bar count or gap count has been re-verified;
- that `max_candles` or `warmup_bars` has an owner-approved value;
- that the proposed experiment is authorized, registered or executable;
- that passing synthetic tests are evidence of market-data integrity;
- that the legacy `/api/v1/backtests/run` endpoint has the same gates. It is not
  the experiment path and was deliberately not changed in Stage 3U.
