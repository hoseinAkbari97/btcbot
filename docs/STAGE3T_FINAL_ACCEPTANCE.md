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
