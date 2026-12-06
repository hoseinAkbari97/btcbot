# Stage 3T — Data Integrity Audit

**STATUS: READ-ONLY AUDIT — NO EXECUTION — NO AUTHORIZATION**

This audit answers one question only: can the proposed BTCUSDT research
experiment be tied to a precisely identified, complete, and reproducible
PostgreSQL candle dataset *before* execution? It inspects the runtime data path,
the stored provenance model, and the recorded dataset metadata. It does not run,
register, or authorize the experiment.

---

## 1. Scope, Method, and Boundaries

### 1.1 Question under audit

The proposed experiment is fixed by Stage 3R:

| Field | Proposed value |
| --- | --- |
| Strategy | `donchian_breakout` |
| Symbol / timeframe | `BTCUSDT` / `1h` |
| Interval | `[2021-01-01T00:00:00Z, 2024-01-01T00:00:00Z)` |
| Parameters | `lookback=20`, `exit_lookback=10`, `stop_fraction="0.02"`, `target_multiple="2"`, `risk_fraction="0.01"` |
| Mode | `research` |
| Dataset file named by prior stages | `backend/data/datasets/BTCUSDT-1h-20210101-20260901.json` |
| `max_candles` | **not owner-approved**; Stage 3R recommends `30000` |

The audit determines whether the rows this request would actually consume from
PostgreSQL are the same rows the owner believes the dataset represents, whether
the selection is complete for the requested interval, and whether the consumed
selection is identified reproducibly.

### 1.2 Method

The audit:

- traced the runtime path from `POST /api/v1/experiments` through submission,
  candle selection, strategy preparation, the backtest runner, manifest
  creation, evaluation, and persistence;
- inspected the candle query, dataset identity builder, manifest builder,
  strategy identity builder, verification service, ingestion path, scheduler,
  Docker Compose configuration, and Alembic head;
- compared the runtime behavior with the dataset-file metadata already recorded
  in Stage 3N and Stage 3R;
- ran a focused set of existing synthetic-fixture tests (Section 2.4).

### 1.3 Boundaries observed

During Stage 3T:

- no market-data file, candle JSON, parquet file, or reserved interval was
  read, decoded, scanned, or queried;
- no PostgreSQL candle table was queried and no persistent database was
  connected to;
- no service was started or stopped;
- no migration was applied;
- no hypothesis or experiment record was created;
- no experiment was registered, submitted, or executed;
- no validation, walk-forward, or out-of-sample operation was run;
- no strategy parameter, cost assumption, threshold, or authorization gate was
  changed;
- no paper or live trading was enabled.

### 1.4 Evidence standard

A statement is treated as established only when the current code or a current
read-only command supports it. Values that were recorded by an earlier stage but
would require reading candle data to re-verify are labelled as *recorded, not
re-verified here*. A file hash is never treated as proof of database contents. A
synthetic-fixture test is never treated as evidence of PostgreSQL or market-data
integrity.

---

## 2. Repository and Runtime State at Audit

### 2.1 Repository state

| Item | Value |
| --- | --- |
| Repository | `/home/hakbari/projects/btcbot` |
| Branch | `main` |
| Audit base HEAD | `174b591ef40e39008e79ca5b69aa8227f78081cd` |
| `origin/main` at audit base | identical to the audit base HEAD |
| Worktree at audit base | clean |
| Stage 3T documents | added after the audit base only |
| Alembic code head | `20261201_0011` (single head) |

### 2.2 Runtime state

| Item | State at audit |
| --- | --- |
| btcbot PostgreSQL service | not running |
| Runtime database revision | not verified |
| Runtime candle rows | not queried or inspected |
| Database connection attempted | no |
| Migration applied | no |
| Hypothesis record | none created in this audit |
| Experiment record | none created in this audit |

A read-only `docker ps` showed unrelated containers only. No `btcbot` PostgreSQL
container was present, so even the existence of the target database could not be
confirmed without starting a service, which this audit was not authorized to do.

### 2.3 Recorded metadata, not re-verified here

The following values were recorded by Stage 3N and Stage 3R. They describe the
dataset file and the strategy source; they are not evidence of PostgreSQL rows
and were not recomputed in Stage 3T.

| Fact | Recorded value |
| --- | --- |
| Dataset file | `backend/data/datasets/BTCUSDT-1h-20210101-20260901.json` |
| Manifest 1h SHA-256 | `52e9ce9b8924bbcb9ed9c69a25017ec5547f7dce6dc79fd70657d9cc7ea8fe69` |
| Manifest 1h bars | `49,642` |
| Manifest 1h gaps / missing | `7` gaps / `14` missing bars |
| Manifest full span | `2021-01-01` through `2026-09-01` |
| Strategy file SHA-256 | `6374b66e450b6eb8c82f5f238d56cdd81b024629af2e0b069847922da6a960a2` |
| Runtime strategy source SHA-256 | `caff67ce7bcf89a1f8e39fa31af4e1f322e8a91be44ec76feb0f6d242539745d` |

The dataset file spans the reserved interval. Stage 3T did not read it.

### 2.4 Synthetic-fixture tests run

The following existing tests were run because the audit makes claims about
candle selection, dataset verification, manifest construction, and the
experiment pipeline:

```text
cd backend && ../.venv/bin/python -m pytest \
  tests/test_dataset_verification.py \
  tests/test_provenance_market_data.py \
  tests/test_validation_partition_loader.py \
  tests/test_provenance_manifest.py \
  tests/test_provenance_strategy.py \
  tests/test_experiment_pipeline.py \
  -q -p no:cacheprovider -o addopts=""
→ 41 passed in 10.15s
```

All 41 tests used synthetic fixtures and SQLite only. They are evidence about
code behavior, not about PostgreSQL contents, market data, or dataset-file
integrity.

### 2.5 What this state does not prove

This state does not prove:

- that a PostgreSQL database exists for this project;
- that it is migrated to the code head;
- that it contains BTCUSDT `1h` rows for the proposed interval;
- that those rows match the dataset file named by prior stages;
- that the rows are complete, single-source, or free of duplicates.

---

## 3. Experiment Submission and Validation Path

### 3.1 Entry point

`POST /api/v1/experiments` calls `submit_experiment()` in
`backend/app/api/routes/experiment.py`, which calls
`ExperimentOrchestrationService.submit()` in
`backend/app/services/experiment/service.py`. Execution is synchronous inside
the request; there is no queue and no separate execution step.

There is no authentication or authorization layer on this route in the current
repository. The only execution boundary is the owner decision process.

### 3.2 Order of operations inside `submit()`

The implementation performs these steps in this order:

1. Freeze the submitted definition as JSON, remove the transport-only `replay`
   and `client_idempotency_key` fields, and compute a SHA-256 configuration
   fingerprint.
2. Resolve the optional hypothesis binding before any candle access. A missing
   or mismatched version is rejected at stage `hypothesis`.
3. Load the candle window from PostgreSQL through `load_candle_selection(...)`.
   Any exception is caught and converted to a rejection at stage `data`.
4. Reject if fewer than two candles were loaded.
5. Compute the legacy dataset content hash `dataset_fingerprint(candles)`.
6. Check the strategy name against the live registry.
7. Build the runtime strategy identity and the idempotency key.
8. Reuse an existing experiment for the same key unless `replay` is true.
9. Build a `StrategyEnvironment` with `available_bars=len(candles)` and call
   `prepare_strategy(...)` to validate capability and configuration.
10. Persist a `DRAFT` experiment and transition it through `VALIDATING`,
    `QUEUED`, and `RUNNING`.
11. Build costs and the optional risk engine, call `run_backtest(...)`, and
    persist the run.
12. Transition to `BACKTEST_COMPLETED`, link the run, and write the immutable
    run manifest.
13. Transition to `EVALUATING`, run the evaluation service, persist the report,
    link it, and transition to `COMPLETED`.

### 3.3 What the data step does not check

The data step is a bounded read, not an integrity gate. It does not:

- validate candle continuity against the timeframe;
- compare the loaded count with the expected count for the interval;
- consult any `DataQualityReport` produced at ingestion;
- pin one data source;
- reject duplicate `open_time` rows across sources;
- reject rows outside the authorized development interval;
- verify the database rows against the dataset-file manifest.

The only data-shape condition before execution is `len(candles) >= 2`. Strategy
capability validation occurs *after* the candle read, using the loaded count, so
a data problem is not detected before the database is queried.

### 3.4 Failure persistence

A rejected submission still writes an `ExperimentRecord` with `status=REJECTED`
and a failure stage/reason. A failure after the run is persisted leaves the run
and any manifest in place and marks the experiment `FAILED`. This is useful for
audit, but it means the endpoint is not a freeze-only registration path: it
always attempts validation and data access first.

### 3.5 Consequence for this audit

The code establishes *what was consumed* after a successful run. It does not
establish *what should have been consumed* before the run. The rest of this
audit therefore separates the consumed-selection identity from the
dataset-file identity and from the unverified database population.

---

## 4. Candle Selection Semantics

### 4.1 The query

`load_candle_selection()` calls `MarketDataRepository.list_candles(symbol,
timeframe, start, end, limit)`. The query in
`backend/app/repositories/market_data.py` is:

```text
WHERE candle.symbol = :symbol AND candle.timeframe = :timeframe
  [AND candle.open_time >= :start] [AND candle.open_time < :end]
ORDER BY open_time DESC, source_id DESC, id DESC
LIMIT :limit
```

The rows are then `reverse()`d into chronological order before the engine sees
them.

The experiment loader passes **no** `source_ids`, so the selection is not pinned
to one provider. It filters on the denormalized `Candle.symbol`, not on
`instrument_id`, so two instruments sharing a ticker string would be merged.

### 4.2 Truncation is silent and drops the earliest bars

Because the database query takes the **newest** `limit` rows first and only then
reverses them, an undersized `max_candles` does not fail, warn, or report a
truncation. It silently discards the **earliest** rows of the requested window
and runs the strategy on the most recent tail.

For the proposed window `[2021-01-01, 2024-01-01)` the expected hourly count is
`26,280` bars. With the submission default `max_candles=5000`, only the final
5,000 hourly rows would reach the engine — roughly the last 208 days, around
`2023-06` through `2023-12`. The strategy's warm-up and most of the requested
period would be absent, while the manifest would still record the requested
`period_start` of `2021-01-01`.

Duplicates make this worse: rows are counted, not unique timestamps. If the same
timestamp is stored under two sources, both consume the limit, so truncation can
begin even when the unique-timestamp count is below the limit.

Stage 3R's proposed `max_candles=30000` exceeds `26,280` and would not truncate a
clean single-source interval. That value is **not owner-approved**, and it does
not protect against duplicate-source inflation.

### 4.3 Bounds

| Bound | Value | Enforced where |
| --- | --- | --- |
| Schema minimum / maximum | `100` / `100_000` | `ExperimentSubmission.max_candles` |
| Loader-side hard cap | none | none in `load_candle_selection` |
| `runner.MAX_CANDLES = 100_000` | declared but unused | not referenced anywhere |

The module constant `MAX_CANDLES` in `backend/app/services/backtest/runner.py` is
dead: a repository-wide search finds no use. The only effective bound is the
Pydantic field constraint.

### 4.4 Determinism, not correctness

Given fixed stored rows, the ordering is deterministic: after reversal, equal
`open_time` values are ordered by ascending `source_id`, then ascending row `id`.
That makes a run reproducible *from whatever the database held at that moment*.

It does not make the selection *correct*:

- it does not pick a canonical source;
- it does not deduplicate equal timestamps;
- it does not filter on `is_closed`;
- it does not check timeframe continuity or gaps;
- it does not check the loaded count against the interval's expected count;
- it does not consult the ingestion-time `DataQualityReport`;
- it does not reject rows outside the authorized development interval.

### 4.5 Consequence

The selection layer is a bounded, deterministic read of current PostgreSQL rows.
It is not an integrity gate. Any completeness claim for the proposed experiment
must therefore be established separately, and is not guaranteed by the loader.

---

## 5. Consumed-Selection Identity and Manifest

### 5.1 Two different dataset hashes exist

The codebase carries two unrelated data hashes. They are not interchangeable and
they cover different fields.

| Property | `dataset_fingerprint` (legacy) | `DatasetIdentity` (3h.1) |
| --- | --- | --- |
| Location | `backend/app/services/backtest/runner.py` | `backend/app/services/provenance/dataset.py` |
| Length | 16 hex characters (truncated) | 64 hex characters (full SHA-256) |
| Inputs per row | `open_time`, `open`, `high`, `low`, `close`, `volume` | all candle fields plus `source_id` |
| Header | none | version, symbol, timeframe |
| Footer | none | row count, first/last `open_time`, duplicate count, sorted `source_ids` |
| Stored as | `run.dataset_version` | manifest `dataset` block |

The legacy hash omits `source_id`, `close_time`, `quote_volume`, `trade_count`,
the taker-buy fields, and `is_closed`. It cannot distinguish the same OHLCV row
served by two providers, and it cannot detect a changed close time or a changed
taker-buy value. It is still computed on submission for the idempotency key and
again inside `run_backtest()` for the persisted run.

`DatasetIdentity` is the stronger record. It is built by
`load_candle_selection()` from the exact ordered rows and their `source_id`s and
is passed unchanged into the manifest, so the manifest's dataset block describes
the rows the engine actually saw, not a re-query.

### 5.2 What the manifest records

The immutable manifest (`RunManifest`, schema `3h.0`) is created after the run is
persisted and contains:

| Block | Contents relevant to this audit |
| --- | --- |
| `strategy` | name, declared version, contract version `3c.0`, capabilities, module, qualname, source SHA-256, source-unavailable reason |
| `dataset` | full `DatasetIdentity`: fingerprint, fingerprint version `3h.1`, candle count, first/last consumed `open_time`, duplicate count, source IDs |
| `market` | requested symbol/timeframe, requested `period_start`/`period_end`, requested `max_candles`, initial capital, currency, parameters fingerprint, hypothesis binding |
| `execution` | mode, accounting model version, git commit, library version, evaluation method version, `allow_short`, risk limits, random seed |
| `cost_model` | fee, spread, slippage, latency, cost scale |
| `declared_outputs` | final equity, trade count, bars processed, legacy dataset version |
| `unavailable` | explicit list of facts that could not be captured (for example a missing git commit) |

The manifest fingerprint is the SHA-256 of the canonical JSON payload. The
requested period and the consumed first/last times are both present, so a
truncated read is *visible after the fact* as a divergence between
`market.period_start` and `dataset.first_open_time`.

### 5.3 What the manifest does not record

The manifest does not record:

- the PostgreSQL server identity, database revision, or migration state;
- when or by which ingestion run the rows were written;
- the raw provider pages or the parquet files written at ingestion;
- the `DataQualityReport` produced at ingestion;
- a hash of `backend/data/datasets/BTCUSDT-1h-20210101-20260901.json`;
- any link asserting that the consumed rows came from that dataset file;
- any expected count derived from the requested interval;
- whether the window was complete, gap-free, or single-source.

It is a faithful record of *what was consumed*, not a certificate that the
consumed data is the dataset the owner intends.

### 5.4 Replay and idempotency

The configuration fingerprint excludes the transport-only `replay` and
`client_idempotency_key` fields. The idempotency key combines that fingerprint
with the legacy dataset hash, the strategy version, the current git commit, and
the optional client key. A replay deliberately salts the key so two executions
are recorded instead of one overwriting the other.

This means resubmitting the same definition against unchanged rows reuses the
existing experiment rather than re-reading the database. A change in rows that
only affects fields outside the legacy hash — a new `source_id` with identical
OHLCV, a changed `close_time`, or a changed taker-buy value — does **not** change
the idempotency key, so such a change could be masked by reuse even though the
stronger `DatasetIdentity` would differ.

---

## 6. Dataset File, PostgreSQL Rows, and Consumed Candles

### 6.1 Three distinct data populations

The proposed experiment is discussed as if one dataset exists. In the current
repository, three different populations are named by different parts of the
system, and no code path asserts that any two of them are equal.

| Population | Where it lives | Who reads it | Identity attached |
| --- | --- | --- | --- |
| **Dataset file** | `backend/data/datasets/BTCUSDT-1h-20210101-20260901.json` | research scripts only | manifest-recorded file SHA-256; spans the reserved interval |
| **PostgreSQL candle rows** | `candles` table | experiment path, backtest CLI | none at rest; only whatever was written |
| **Consumed selection** | in-process tuple for one run | backtest engine | `DatasetIdentity` 3h.1, stored in the run manifest |

### 6.2 The dataset file is not imported into PostgreSQL

A repository-wide search finds no importer from `data/datasets/*.json` into the
`candles` table. The dataset files are read directly by research scripts:

- `backend/scripts/run_event_research.py` loads a dataset JSON and runs the
  event research pass;
- `backend/scripts/run_segmented_research.py` streams a dataset JSON in bounded
  segments;
- `backend/app/services/research/streaming.py` documents the dataset files as
  the canonical copy and reads them incrementally.

The experiment path never touches these files. It reads the `candles` table
through `load_candle_selection()`. The two paths share a symbol and timeframe
string; they do not share rows, a hash, or an import step.

### 6.3 PostgreSQL is populated only by provider ingestion

The `candles` table is written by `HistoricalIngestionService.ingest()` and by
the scheduled catch-up job, both of which:

1. fetch candles from a provider (Binance or Kraken) over HTTP;
2. keep only `is_closed` candles;
3. validate the batch with `CandleValidator`;
4. write valid candles to a parquet file;
5. `upsert_candles()` the valid candles into PostgreSQL under the provider's
   `DataSource` and the instrument;
6. write a `DataQualityReport` with counts and issues.

The validator checks timezone awareness, OHLC consistency, positive prices,
non-negative volume, timeframe alignment, ordering, duplicate timestamps
*within the fetched batch*, gaps, and extreme returns. It does **not** compare
the batch against the dataset file, and it does not call the dataset file a
source.

The upsert key is `(instrument_id, source_id, timeframe, open_time)`. Rows from
different providers are therefore legal duplicates at the same `open_time`, and
re-running an upsert updates the stored values for that source rather than
creating a history.

### 6.4 No bridge exists between the populations

No code path:

- imports the dataset file into PostgreSQL;
- hashes the dataset file at experiment time;
- compares the consumed selection with the dataset file;
- records which ingestion run supplied the consumed rows;
- records or checks the `DataQualityReport` for the consumed window;
- proves that the database was migrated to the code head before writing.

The file SHA-256 and bar counts recorded by Stage 3N and Stage 3R therefore
describe the dataset file, not the rows the experiment would consume. They are
*recorded, not re-verified here*, and they are not evidence about PostgreSQL.

### 6.5 Consequence

A successful manifest verification would prove that the PostgreSQL rows still
match the rows a run consumed. It would not prove that those rows are the
dataset file, that the database is the intended database, or that the window is
complete. The proposed experiment must be authorized against the PostgreSQL
population explicitly, or a dataset→database bridge must be added and verified
first.

That bridge is application work and was not implemented in this audit.

---

## 7. Completeness, Continuity, and Warm-Up

### 7.1 Expected count for the proposed interval

The proposed window is `[2021-01-01T00:00:00Z, 2024-01-01T00:00:00Z)`. The three
calendar years 2021, 2022 and 2023 each contain 365 days and the window excludes
2024, so it contains `1,095` days, or:

```text
1,095 days × 24 hours = 26,280 hourly bars
```

No code in the experiment path computes this number or compares it with the
loaded row count.

### 7.2 No completeness gate exists

The experiment path accepts any non-empty selection of at least two candles. It
never checks:

- that the first consumed `open_time` equals the requested `start`;
- that the last consumed `open_time` is within one timeframe of the requested
  `end`;
- that the consumed count equals the expected count;
- that consecutive bars are exactly one timeframe apart;
- that the consumed rows are unique by `open_time`.

The `DataQualityReport.missing_count` recorded at ingestion is per fetched batch
and is never read by the experiment. Even if it were, batch-level counts do not
capture gaps between separate ingestion runs.

### 7.3 Gaps are silently traversed

The engine iterates over the supplied candles in order and does not synthesize,
flag, or reject missing intervals. `backend/app/services/backtest/engine.py`
contains no gap detection over the series; its `timedelta` use is for
position time limits and ledger rules, not for data continuity. A missing hour
therefore becomes a single step from one bar to the next, and pending orders
fill at the next available bar rather than at the intended time.

The previously recorded dataset-file metadata says the full 1h file contains
`7` gaps and `14` missing bars over `2021-01-01` through `2026-09-01`. Those
values are *recorded, not re-verified here*; they describe the file, not the
PostgreSQL rows, and the experiment path would not enforce them even if they
were loaded.

### 7.4 Duplicate timestamps are not collapsed

If two providers have written the same `open_time`, the loader returns both
rows. The engine processes both as separate bars at the same timestamp. There is
no deduplication in the loader, the engine, or the experiment service. The
manifest records the `duplicate_open_times` count, so the condition is visible
after the fact, but it does not block execution, alter the strategy input, or
reduce the idempotency risk described in Section 5.4.

### 7.5 Warm-up is inside the window, not before it

The loader queries exactly `[request.start, request.end)`. It does not fetch any
candles before `request.start` as warm-up context. The Donchian strategy needs
`lookback + 1 = 21` bars of history before it can emit an entry, and
`exit_lookback + 1 = 11` bars before it can emit an exit. Those initial bars are
the first bars *inside* the requested window.

Capability validation uses `available_bars=len(candles)`, so a very short window
is rejected, but no mechanism supplies pre-window indicator state. The proposed
interval is long enough that this affects only the opening bars, yet it means
the first signals are computed from less history than the strategy's own
definition assumes.

### 7.6 Consequence

For the proposed interval, completeness is an empirical property of the
PostgreSQL rows, not something the code establishes. A clean run requires the
database to contain all `26,280` unique, single-source, closed hourly bars with
no gaps or duplicates, and the audit cannot confirm that without querying the
database, which was out of scope.

The loader would accept an incomplete or duplicated window and label it with a
valid `DatasetIdentity`. The identity proves *what was consumed*, not that the
window was complete.

---

## 8. Reserved-Data and Out-of-Sample Enforcement

### 8.1 Recorded governance boundaries

Stage 3N records two half-open intervals:

| Interval | Bounds | Status |
| --- | --- | --- |
| Authorized development | `[2021-01-01T00:00:00Z, 2024-07-01T00:00:00Z)` | available for development |
| Reserved / restricted | `[2024-07-01T00:00:00Z, 2026-09-01T00:00:00Z)` | holdout; requires separate authorization |

The proposed experiment interval `[2021-01-01T00:00:00Z, 2024-01-01T00:00:00Z)`
ends six months before the reserved boundary. It is therefore fully inside the
development interval and intersects nothing reserved. That is an arithmetic and
governance fact; it is not enforced by the experiment code.

### 8.2 The experiment path has no interval guard

The submission schema validates only that `start < end` and that both are
timezone-aware. It has no lower bound, no upper bound, and no comparison with
the development or reserved intervals. `submit()` passes `request.start` and
`request.end` straight to the candle loader.

The execution mode does not help:

- `ExperimentSubmission.mode` is `Literal["research"]`, so a caller cannot even
  request a different mode string;
- `submit()` calls `run_backtest(..., mode=RunMode.RESEARCH)` unconditionally, so
  execution is always recorded as research;
- the evaluation config's `allowed_modes=("research",)` is a check on that mode
  string. Because execution is always research, it cannot detect a request for
  reserved dates.

A submission naming `[2024-07-01, 2026-09-01)` would therefore load reserved-era
rows if they exist in PostgreSQL, run them as a research backtest, and pass the
evaluation mode check.

### 8.3 The split filter is not on the experiment path

`backend/app/services/research/split_filter.py` defines the development,
validation and out-of-sample splits and provides `assign_split_to_time()` and
`filter_events_for_split()`. A repository-wide search shows these are used only
by `backend/app/services/research/setup1.py`, the Setup 1 research evaluator.
The experiment/backtest path never imports `split_filter` and never assigns a
row to a split.

### 8.4 The strict validation path is separate and deny-by-default

A separate temporal-validation subsystem exists:

- `/api/v1/validation` uses `AuthorizationGate`, whose production default is
  `UnavailableAuthorizationProvider` — it returns no record, so every request is
  denied unless an external provider is injected;
- `partition_loader.py` enforces one evaluated partition, bounded warm-up,
  hard failure on truncation, duplicate source rows, out-of-window rows, or a
  fingerprint mismatch.

That path is deliberately stricter than the experiment path. It is also **not
wired to experiments**: the experiment service does not use the partition
loader, the authorization gate, or the partition schemas.

### 8.5 Consequence

For the proposed experiment, reserved-data protection is procedural, not
enforced. The code will not refuse a reserved interval; the owner must fix the
interval and the authorization boundary explicitly. No out-of-sample operation
was run in this audit, and the proposed interval does not cross the recorded
reserved boundary.

---

## 9. Verification Capability and Limits

### 9.1 What `verify_dataset()` does

`verify_dataset(session, dataset, market)` in
`backend/app/services/provenance/verification.py` is a read-only re-check of a
stored manifest's dataset block. It:

1. requires `fingerprint_version == "3h.1"`;
2. requires a 64-hex fingerprint and a valid non-negative integer count;
3. refuses a count above `MAX_VERIFY_CANDLES = 100_000`;
4. requires a non-empty list of recorded source IDs;
5. parses the manifest's `symbol`, `timeframe`, `period_start` and `period_end`;
6. re-streams current PostgreSQL rows for those sources, symbol, timeframe and
   **requested** period, in ascending `(open_time, source_id, id)` order, bounded
   to `expected_count + 1` rows;
7. rebuilds a `DatasetIdentity` and compares count first, then fingerprint;
8. returns `verified`, `changed`, `unavailable`, or `corrupted` with a reason.

The scan is keyset-paginated and bounded, and it reads only the recorded
sources, so an unrecorded source cannot be silently included.

### 9.2 What `verify_report()` does

`verify_report()` reconciles a stored evaluation report against the run and,
when present, the run manifest. It checks the report schema version, run ID,
method version, accounting model version, reconciliation status, input
fingerprint, and manifest fingerprint. It never re-runs the backtest and never
edits stored evidence. Its role is to confirm that the stored report is the one
computed from the recorded run, not to validate the underlying market data.

### 9.3 The truncation inconsistency

Verification re-scans **ascending from the requested `period_start`**, but the
original loader selected the **newest** `max_candles` rows before reversing.
When the requested period holds more rows than were consumed, the two scans do
not describe the same rows:

- the manifest records the latest `N` rows and their count/fingerprint;
- verification scans the earliest `N + 1` rows from `period_start`.

The observed count then differs from the manifest count, and an unchanged
database is reported as `changed`. This is a self-consistency limitation, not
data corruption. It does not arise when the period contains no more rows than
`max_candles`, as would be the case for the proposed `26,280`-bar interval with
an approved `max_candles=30000`, but it would arise with the default
`max_candles=5000`.

### 9.4 What verification cannot establish

Even a `verified` result does not establish that:

- the database is the intended database, or migrated to the code head;
- the consumed window is complete for the requested interval;
- the consumed rows match the dataset file;
- the source choice is the intended source;
- the manifest itself was not built from an already-incomplete selection.

The identity and the verification are computed from the same selection. A
selection that is consistently missing rows, or consistently drawn from the
wrong-but-recorded source, produces a matching fingerprint and a `verified`
result. Verification answers "do these stored rows still match the manifest?",
not "is this the right data?".

### 9.5 Consequence

Manifest verification is a useful tamper and drift check. It is not a
data-integrity audit of the experiment's inputs, and it cannot substitute for
querying and reconciling the PostgreSQL population before execution.

---

## 10. Findings and Preconditions

### 10.1 Findings

| ID | Finding | Severity | Evidence |
| --- | --- | --- | --- |
| F1 | The named dataset file and the PostgreSQL rows are separate populations with no importer, hash link, or reconciliation between them. | High | Sections 6.1–6.5 |
| F2 | `max_candles` truncation is silent and drops the **earliest** rows; the default `5000` is far below the `26,280` bars the proposed interval needs. | High | Sections 4.2, 7.1 |
| F3 | The loader does not pin a source and does not deduplicate equal timestamps, so multi-source rows can be mixed and counted twice. | High | Sections 4.1, 4.4, 7.4 |
| F4 | No completeness, continuity, gap, duplicate, or expected-count gate exists before execution. | High | Sections 3.3, 7.2–7.3 |
| F5 | The experiment path has no reserved-interval guard; mode is hardcoded `research`, so the evaluation mode check cannot detect a reserved-date request. | High | Section 8.2 |
| F6 | The legacy 16-hex dataset hash omits `source_id`, `close_time`, quote/taker fields and `is_closed`; idempotency can reuse a run across such changes. | Medium | Sections 5.1, 5.4 |
| F7 | Manifest verification is drift-only and has an ascending-versus-latest truncation inconsistency when `max_candles` binds. | Medium | Section 9.3 |
| F8 | Runtime PostgreSQL existence, revision, and candle contents were not verified because no database was running and querying was out of scope. | Blocking to certification | Section 2.2 |
| F9 | There is no registration-only path; `POST /api/v1/experiments` executes synchronously and always attempts data access. | High | Section 3.1, 3.4 |
| F10 | `max_candles=30000` is a Stage 3R recommendation, not an owner-approved value. | Blocking to execution | Section 1.1, 4.2 |

### 10.2 What the code inspection establishes

The following are supported by current code and are not in doubt:

- the experiment consumes PostgreSQL `candles`, not the dataset JSON;
- the manifest records the exact consumed selection with the `3h.1` identity,
  including source IDs, row count, first/last `open_time`, and duplicate count;
- selection ordering is deterministic for fixed stored rows;
- undersized `max_candles` silently drops the earliest rows;
- no reserved-interval check, completeness check, or dataset-file link exists on
  the experiment path;
- the endpoint executes rather than merely registering.

### 10.3 What remains unestablished

The audit cannot currently certify:

- that a PostgreSQL database for this project exists and is migrated;
- that it holds BTCUSDT `1h` rows for `[2021-01-01, 2024-01-01)`;
- that those rows are complete, unique, single-source, closed, and gap-free;
- that they correspond to the named dataset file;
- that a future submission would consume the same rows a later verification
  would see.

### 10.4 Preconditions before execution

Before the proposed experiment can be executed, the owner must resolve, at
minimum:

1. **Owner decisions A–E** prepared in Stage 3R. None were supplied at Stage 3S
   and none are supplied here.
2. **`max_candles`**: approve an explicit value that cannot truncate the intended
   interval, accounting for duplicate rows. `30000` is a recommendation, not an
   approval.
3. **Source policy**: pin one authoritative `source_id` for the experiment, or
   define deduplication and precedence rules.
4. **Database population evidence**: an authorized read-only query establishing
   the runtime revision and the row count, gaps, duplicates, and source mix for
   the interval.
5. **Dataset identity decision**: either import the named dataset file into
   PostgreSQL with a recorded bridge, or declare PostgreSQL authoritative and
   retire the file-based claim for this experiment.
6. **Reserved-data control**: add an enforced interval guard or record an
   explicit procedural control that the code does not currently provide.
7. **Registration versus execution**: decide whether a freeze-only registration
   path is required; it does not exist today.
8. **Verification scope**: treat manifest verification as a drift check, not as
   proof of completeness or of dataset-file identity.

### 10.5 Audit conclusion

The code can identify and reproduce *what it consumed*. It cannot, by itself,
establish that what it would consume is the complete, intended dataset. At the
time of this audit the PostgreSQL population was never inspected, so no
dataset-level integrity claim can be certified. The verdict and its conditions
are recorded in `docs/STAGE3T_FINAL_ACCEPTANCE.md`.

This audit does not authorize registration, execution, validation,
out-of-sample work, or trading.
