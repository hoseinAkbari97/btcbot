# Stage 3T — Final Acceptance

**STATUS: READ-ONLY GOVERNANCE VERDICT — NO EXECUTION — NO AUTHORIZATION**

This document closes the Stage 3T read-only data-integrity audit. It states
whether the proposed BTCUSDT research experiment can be tied to a precisely
identified, complete, reproducible PostgreSQL candle dataset before execution.
It creates no hypothesis or experiment record, starts no service, reads no
market data, and authorizes nothing.

---

## 1. Decision

**DECISION: NOT READY**

The experiment path can identify and reproduce *what it consumed* after a run,
but the audit could not verify the PostgreSQL population at all, and several
high-severity structural gaps remain between the rows the experiment would read
and the complete dataset the owner intends. The dataset therefore cannot be
certified as complete and reproducible before execution.

The detailed evidence is in `docs/STAGE3T_DATA_INTEGRITY_AUDIT.md`.

---

## 2. Repository State at Verdict

| Item | Value |
| --- | --- |
| Repository | `/home/hakbari/projects/btcbot` |
| Branch | `main` |
| Audit base HEAD | `174b591ef40e39008e79ca5b69aa8227f78081cd` |
| HEAD at verdict | recorded in Section 8 |
| `origin/main` at verdict | identical to HEAD |
| Worktree at verdict | clean |
| Alembic code head | `20261201_0011` (single head) |
| Runtime PostgreSQL revision | not verified |
| Stage 3T commits | ten documentation commits after the audit base |
| Application files changed | none |
| Migrations applied | none |
| Services started or stopped | none |
| Hypotheses or experiments created | none |
| Market data read or queried | none |

---

## 3. Scope and Boundaries Observed

Stage 3T was authorized as inspection, design, and documentation only. During
the audit:

- no market-data file, candle JSON, parquet file, or reserved interval was read,
  decoded, scanned, or queried;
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

Stage 3T is not execution authorization. It does not supply any of the Stage 3R
owner decisions A–E, and it does not infer approval from silence.

---

## 4. Commands Executed and Actual Results

| Command | Result |
| --- | --- |
| `git status --short`, `git log`, `git rev-parse HEAD origin/main` | branch `main`; worktree clean; HEAD equal to `origin/main` at each checkpoint |
| `docker ps --format ...` | unrelated containers only; no btcbot PostgreSQL container |
| `alembic heads` | `20261201_0011` (single head) |
| `grep`/`sed` over `backend/app` | read-only code inspection of the experiment path, selection, provenance, verification, ingestion, validation, and configuration |
| focused pytest suite (Section 4.1) | `41 passed in 10.15s` |

### 4.1 Focused synthetic-fixture tests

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
integrity. They do not validate the proposed experiment.

---

## 5. Audit Findings

The audit in `docs/STAGE3T_DATA_INTEGRITY_AUDIT.md` records ten findings. The
ones that drive the verdict are:

| ID | Finding | Severity |
| --- | --- | --- |
| F1 | The named dataset file and PostgreSQL are separate populations with no importer, hash link, or reconciliation. | High |
| F2 | `max_candles` truncation silently drops the **earliest** rows; the default `5000` is far below the `26,280` bars the proposed interval needs. | High |
| F3 | The loader does not pin a source and does not deduplicate equal timestamps. | High |
| F4 | No completeness, continuity, gap, duplicate, or expected-count gate exists before execution. | High |
| F5 | No reserved-interval guard exists on the experiment path; mode is always `research`, so the evaluation mode check cannot detect reserved dates. | High |
| F6 | The legacy 16-hex hash omits `source_id`, `close_time`, quote/taker fields and `is_closed`; idempotency can mask such changes. | Medium |
| F7 | Manifest verification is drift-only and inconsistent when `max_candles` binds. | Medium |
| F8 | Runtime PostgreSQL existence, revision, and contents were never verified. | Blocking to certification |
| F9 | No registration-only path exists; the endpoint executes synchronously. | High |
| F10 | `max_candles=30000` is a recommendation, not an owner-approved value. | Blocking to execution |

The full finding text, evidence, and section references are in the audit
document.

---

## 6. What Could and Could Not Be Certified

### 6.1 Established by code inspection

- the experiment consumes PostgreSQL `candles`, not the dataset JSON;
- the run manifest records the exact consumed selection with the `3h.1`
  identity, including source IDs, row count, first/last `open_time`, and
  duplicate count;
- selection ordering is deterministic for fixed stored rows;
- undersized `max_candles` silently drops the earliest rows;
- no reserved-interval, completeness, or dataset-file check exists on the
  experiment path;
- the endpoint executes rather than merely registering.

### 6.2 Not established

- that a PostgreSQL database for this project exists and is migrated;
- that it holds BTCUSDT `1h` rows for `[2021-01-01, 2024-01-01)`;
- that those rows are complete, unique, single-source, closed, and gap-free;
- that they correspond to the named dataset file;
- that a future submission would consume the same rows a later verification
  would see.

Because the second list is empty of evidence, the dataset cannot be certified as
complete and reproducible before execution.
