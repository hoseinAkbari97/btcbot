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
