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
