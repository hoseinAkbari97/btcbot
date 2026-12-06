# Stage 3U — Final Acceptance

**STATUS: IMPLEMENTATION ACCEPTANCE — SYNTHETIC TESTS ONLY — NO MARKET DATA — NO AUTHORIZATION**

This document closes Stage 3U. It records the fail-closed controls that were
implemented, the exact commands and results observed, and the conditions that
remain before the proposed BTCUSDT research experiment may be run.

Stage 3U created no hypothesis or experiment record, started or stopped no
service, read no market data, connected to no permanent PostgreSQL database,
applied no migration to a runtime database, ran no validation or OOS, and
authorized nothing.

---

## 1. Decision

**DECISION: READY WITH CONDITIONS**

The experiment path now refuses to execute unless one source, one passing
ingestion batch, the authorized interval, the declared warm-up and every candle
in the selected window pass an explicit preflight. The implementation and its
synthetic tests are complete.

It is not `IMPLEMENTATION COMPLETE — SYNTHETIC TESTS PASS` as an acceptance to
run the proposed experiment, because the recorded dataset file is still not
imported into PostgreSQL, the runtime database and its revision were not
verified, `max_candles` and `warmup_bars` have no owner-approved values, and the
Stage 3R owner decisions remain absent. Passing synthetic tests are not evidence
of dataset integrity.

---

## 2. Repository State at Verdict

| Item | Value |
| --- | --- |
| Repository | `/home/hakbari/projects/btcbot` |
| Branch | `main` |
| Stage 3T base HEAD | `87c509bed21b9028377cead378ed2fd7b2830caf` |
| Stage 3U commit range | `87c509b..7f2959c`, plus the commit that adds this file |
| `origin/main` | identical to the final HEAD |
| Worktree | clean |
| Alembic code head | `20261206_0012` (single head) |
| Runtime PostgreSQL revision | not verified |
| Services started or stopped | none |
| Hypotheses or experiments created | none |
| Market data read or queried | none |
| Migration applied to a runtime database | none |

---

## 3. Commit Record

| Commit | Purpose |
| --- | --- |
| `3980fcb` | Add the versioned, deny-by-default development/reserved policy. |
| `109e896` | Add nullable ingestion-identity columns and the single migration. |
| `a2a3d31` | Fingerprint the accepted ingestion population. |
| `f44dd53` | Resolve a pinned source + ingestion identity, refusing inference. |
| `18f9e86` | Reject silent candle truncation with an interval-first loader. |
| `f8b3d11` | Add the fail-closed candle preflight. |
| `cebdfb8` | Gate the experiment path on policy, identity, selection and preflight; record the facts in the manifest. |
| `df5e666` | Test fresh/upgrade/downgrade of the ingestion-identity migration. |
| `4b51004` | Refuse failed quality reports as run identity. |
| `a850dd4` | Test explicit warm-up on the experiment path. |
| `7f2959c` | Add the Stage 3U implementation document. |
| commit that adds this file | Add this acceptance record (`git log -1 -- docs/STAGE3U_FINAL_ACCEPTANCE.md`). |

All commits were pushed to `origin/main` and verified.

---

## 4. Commands and Actual Results

### 4.1 Stage 3U-focused tests

```text
cd backend && ../.venv/bin/python -m pytest \
  tests/test_data_policy.py \
  tests/test_data_integrity_selection.py \
  tests/test_data_integrity_preflight.py \
  tests/test_provenance_source_identity.py \
  tests/test_experiment_data_integrity.py \
  tests/test_ingestion.py \
  -q -p no:cacheprovider -o addopts=""
→ 43 passed in 5.34s
```

### 4.2 Migration and existing experiment-flow tests

```text
cd backend && ../.venv/bin/python -m pytest \
  tests/test_migrations.py \
  tests/test_experiment_pipeline.py \
  tests/test_experiment_curves.py \
  tests/test_experiment_hypothesis_binding.py \
  tests/test_verification_api.py \
  -q -p no:cacheprovider -o addopts=""
→ 52 passed in 17.79s
```

### 4.3 Full backend suite, single worker

```text
cd backend && ../.venv/bin/python -m pytest -q -p no:cacheprovider -o addopts=""
→ 1020 passed, 1 warning in 1379.19s (0:22:59)
```

### 4.4 Static checks on changed Python

```text
cd backend && ../.venv/bin/ruff check <changed python files>
→ All checks passed!

.venv/bin/mypy --cache-dir /tmp/stage3u-mypy-cache \
  backend/app/models/market_data.py \
  backend/app/repositories/market_data.py \
  backend/app/schemas/experiment.py \
  backend/app/services/backtest/runner.py \
  backend/app/services/data_integrity \
  backend/app/services/experiment/service.py \
  backend/app/services/market_data/ingestion.py \
  backend/app/services/provenance/source.py
→ Success: no issues found in 10 source files
```

The frontend was not changed and was not run.

The single full-suite warning is a pre-existing `PytestReturnNotNoneWarning` in
`tests/test_accounting_persistence.py` (a helper returning a value). It is
unrelated to Stage 3U and was not changed.

---

## 5. What the Implementation Now Enforces

| Stage 3T finding | Stage 3U control |
| --- | --- |
| F2 — silent earliest-row truncation | Interval is filtered first; `limit + 1` is requested; overflow is rejected; the manifest records the limit and observed counts. |
| F3 — unpinned sources / duplicates | Exactly one `source_id` is required; the ascending query pins it; the preflight rejects any other source and any duplicate open time. |
| F4 — no completeness gate | Preflight requires exact expected timestamps, closed bars, chronological order, no gaps, exact warm-up, expected counts and a consumed fingerprint. |
| F5 — no reserved-interval guard | Versioned policy rejects any interval or warm-up outside `[2021-01-01T00:00:00Z, 2024-07-01T00:00:00Z)` before any candle read. |
| F6 — weak legacy hash | The manifest records a canonical consumed fingerprint in addition to the legacy hash. |
| F7 — drift-only manifest verification | The manifest now records policy, ingestion, preflight and warm-up facts from execution time. |
| F1 / F8 — file and database are separate, runtime unverified | A passing `DataQualityReport` with a canonical fingerprint and coverage is required; the file-to-database population is still not reconciled. |
| F9 — no registration-only path | Not addressed by Stage 3U; the experiment endpoint still executes synchronously. |
| F10 — `max_candles=30000` is only a recommendation | Not decided by Stage 3U; the default `5000` now causes a rejection instead of a silent truncation. |

---

## 6. Conditions Before the Proposed Experiment

The following are **conditions**, not completed work:

1. **Import or reconcile the data population.** The recorded dataset file
   `backend/data/datasets/BTCUSDT-1h-20210101-20260901.json` is not imported into
   PostgreSQL by any Stage 3U code. The owner must either import it with a
   passing `DataQualityReport` (`import_kind="dataset_file"`,
   `dataset_file_sha256=52e9ce9b8924bbcb9ed9c69a25017ec5547f7dce6dc79fd70657d9cc7ea8fe69`)
   or pin a provider ingestion report whose rows are separately verified.
2. **Approve the data window and count.** The proposed interval needs about
   `26,280` hourly evaluation bars. `max_candles` must be set to a value at least
   that large, and `warmup_bars` must be set to the value the strategy actually
   requires. Stage 3U does not choose either value.
3. **Apply and verify the migration.** Apply Alembic revision `20261206_0012` to
   the runtime database and verify the revision. Stage 3U tested the migration
   only against isolated SQLite files.
4. **Verify PostgreSQL completeness read-only.** Recompute the pinned ingestion
   coverage, gaps, duplicates and stored-row fingerprint directly from
   PostgreSQL. Synthetic fixtures cannot establish this.
5. **Supply the Stage 3R owner decisions A–E.** Stage 3U supplies none of them.
   Nothing here is execution authorization.
6. **Use the experiment path, not the legacy backtest endpoint.** The legacy
   `/api/v1/backtests/run` and CLI path still use the older loader and are not
   gated by this preflight. They are not the approved experiment path.

Until conditions 1–5 are met, the safe outcome is that the experiment path
rejects the request. That rejection is the intended fail-closed behavior.

---

## 7. Non-Claims

- The recorded dataset SHA-256, bar count and gap count were **not** re-verified
  in Stage 3U.
- The existence, revision and contents of the runtime PostgreSQL database were
  **not** verified.
- The proposed `donchian_breakout` experiment was **not** registered, submitted
  or executed.
- No strategy parameter, cost assumption, threshold or authorization gate was
  changed.
- No paper or live trading was enabled.
- A green synthetic test suite is evidence about control logic, not about
  market-data integrity, profitability or research validity.
