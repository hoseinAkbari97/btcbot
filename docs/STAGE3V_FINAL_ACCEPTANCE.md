# Stage 3V — Final Acceptance

**STATUS: READY WITH CONDITIONS — DATASET IMPORTED AND RECONCILED — EXPERIMENT NOT AUTHORIZED**

This document closes Stage 3V. The approved development dataset was imported into
the dedicated btcbot PostgreSQL database and its stored rows were reconciled
against the source file. The proposed experiment is still not ready to run
because the data contains 14 missing bars and the owner has not approved a gap
policy, a warm-up value, or the candle limit.

Stage 3V created no hypothesis record, registered no experiment, executed no
backtest, ran no validation or OOS, and authorized nothing.

---

## 1. Decision

**DECISION: READY WITH CONDITIONS**

Import and reconciliation succeeded: the file fingerprint matches, the stored
rows reproduce the source fingerprint exactly, and the import is idempotent.
However the import is deliberately not marked `passed` because 14 expected bars
are absent, and the Stage 3U preflight therefore blocks the proposed
experiment. That block is the intended fail-closed behaviour.

---

## 2. Repository and database state

| Item | Value |
| --- | --- |
| Repository | `/home/hakbari/projects/btcbot` |
| Branch | `main` |
| Stage 3U base HEAD | `87c509bed21b9028377cead378ed2fd7b2830caf` |
| Stage 3V commit range | `87c509b..8eef3ed`, plus the commit that adds this file |
| `origin/main` | identical to final HEAD |
| Worktree | clean |
| Alembic code head | `20261206_0013` (single head) |
| Runtime PostgreSQL revision | `20261206_0013` (verified) |
| PostgreSQL service | running (`btcbot-postgres-1`, postgres:16-alpine) |
| Database / user | `btcbot` / `btcbot` |
| Database size | 37 MB |
| Hypotheses / experiments / backtests | none |
| Services started or stopped | postgres started (only) |
| Market data read or queried | development interval only |
| Migration applied to runtime database | `20261206_0012`–`20261206_0013` |

---

## 3. Commit record

| Commit | Purpose |
| --- | --- |
| `bca73c6` | Add the streaming dataset window reader. |
| `ead2fed` | Add reconciliation columns for ingestion reports. |
| `4b3e453` | Add streaming candle reconciliation. |
| `1c71e18` | Expose the dataset window as a streaming iterator. |
| `55c3e66` | Import a dataset window into a dedicated source. |
| `646657d` | Refuse unreconciled dataset imports as run identity. |
| `7ac1381` | Add the dataset import command. |
| `b528028` | Record the dataset import and reconciliation evidence. |
| `8eef3ed` | Mark the synthetic dataset fixture reconciled. |
| commit adding this file | Record Stage 3V final acceptance. |

All commits were pushed to `origin/main` and verified.

---

## 4. Import status

| Item | Value |
| --- | --- |
| Source file | `backend/data/datasets/BTCUSDT-1h-20210101-20260901.json` |
| File SHA-256 | `52e9ce9b8924bbcb9ed9c69a25017ec5547f7dce6dc79fd70657d9cc7ea8fe69` (matches documentation) |
| Imported interval | `[2021-01-01T00:00:00Z, 2024-07-01T00:00:00Z)` |
| Source ID | `40170187-3205-4609-819e-4b02ad467a7c` |
| Source name | `dataset_file:BTCUSDT-1h-20210101-20260901.json` |
| First ingestion ID | `4dc31910-9e3a-44df-b396-ba2f4348c13e` |
| Idempotent re-run ID | `77955dfa-c43c-4641-aeed-0e70cffe8178` |
| Stored rows | 30,634 (distinct: 30,634) |
| Missing intervals | 14 (7 gaps) |
| Duplicate open times | 0 |
| Reserved rows stored | 0 |
| Importer version | `3v.1` |
| Report status | `passed_with_gaps` (`passed = false`) |
| Reconciliation | **passed** — source and database fingerprints identical |

---

## 5. Reconciliation status

| Check | Result |
| --- | --- |
| Symbol / timeframe | `BTCUSDT` / `1h` — match |
| Interval | exact half-open window — match |
| Row count | 30,634 — match |
| First open time | `2021-01-01T00:00:00Z` — match |
| Last open time | `2024-06-30T23:00:00Z` — match |
| Duplicate timestamps | 0 — match |
| Missing intervals | 14 — documented, not waived |
| OHLCV values | match (fingerprint includes every field) |
| Stable ordering | match |
| Canonical fingerprint (`3h.1`) | `4686678701372973a2a20640e8dc4b4dacc5d03e3381560d79928ea11945d98f` — identical |
| Independent PostgreSQL row digest | `05447e9018af5102ffd8ed9f303e442e` — unchanged after re-import |

---

## 6. Test commands and results

### Stage 3V-focused tests

```text
cd backend && ../.venv/bin/python -m pytest \
  tests/test_dataset_file.py \
  tests/test_dataset_import.py \
  tests/test_reconciliation.py \
  tests/test_provenance_source_identity.py \
  tests/test_migrations.py \
  -q -p no:cacheprovider -o addopts=""
→ 55 passed in 6.8s
```

### Existing Stage 3U / experiment-flow tests

```text
cd backend && ../.venv/bin/python -m pytest \
  tests/test_data_policy.py \
  tests/test_data_integrity_selection.py \
  tests/test_data_integrity_preflight.py \
  tests/test_experiment_data_integrity.py \
  tests/test_experiment_pipeline.py \
  tests/test_experiment_curves.py \
  tests/test_experiment_hypothesis_binding.py \
  tests/test_report_verification.py \
  tests/test_verification_api.py \
  tests/test_ingestion.py \
  -q -p no:cacheprovider -o addopts=""
→ 94 passed in 31.0s
```

### Full backend suite (single worker)

```text
cd backend && ../.venv/bin/python -m pytest -q -p no:cacheprovider -o addopts=""
→ 1014 passed, 36 failed, 1 warning in 1375.55s
```

The 36 failures were all caused by the new reconciliation gate rejecting a
synthetic dataset-file report that had never been marked reconciled. The test
fixture was corrected (`reconciliation_status="passed"`) and the affected groups
then passed:

```text
cd backend && ../.venv/bin/python -m pytest \
  tests/test_experiment_curves.py tests/test_experiment_pipeline.py \
  tests/test_experiment_hypothesis_binding.py tests/test_report_verification.py \
  tests/test_verification_api.py \
  -q -p no:cacheprovider -o addopts=""
→ 42 passed in 18.67s
```

A second full-suite run was not repeated; the only failures were the 36 above,
all of which now pass in their groups.

### Static checks on changed Python

```text
cd backend && ../.venv/bin/ruff check <changed python files>
→ All checks passed!

.venv/bin/mypy --cache-dir /tmp/stage3v-mypy-cache \
  backend/app/models/market_data.py \
  backend/app/repositories/market_data.py \
  backend/app/services/market_data/dataset_file.py \
  backend/app/services/market_data/dataset_import.py \
  backend/app/services/data_integrity/reconciliation.py \
  backend/app/services/provenance/source.py
→ Success: no issues found in 6 source files
```

The frontend was not changed and was not run.

---

## 7. Read-only experiment-source verification

| Check | Result |
| --- | --- |
| Source resolvable and enabled | yes (`dataset_file:BTCUSDT-1h-…`) |
| Source explicitly pinned | yes — experiments must name `source_id` |
| Experiment path uses Stage 3U loader/preflight | yes |
| Proposed interval `[2021-01-01, 2024-01-01)` contained in imported population | yes (26,266 stored bars, first `2021-01-01`, last `2023-12-31T23:00Z`) |
| Warm-up without crossing the boundary | **no** for any `warmup_bars > 0` — see §8 |
| Candle limit semantics explicit and tested | yes — interval is filtered first; `max_candles=5000` raised `CandleLimitExceeded` instead of truncating |
| No default limit can silently truncate | yes — `load_experiment_selection` rejects overflow |
| Manifest can identify the consumed population | yes — `market.data_integrity` records policy, ingestion and preflight facts |
| Pinned identity resolves today | **no** — report `passed = false` (14 missing bars) |

---

## 8. Proposed experiment configuration — not executed

Preserved configuration:

- Instrument: `BTCUSDT`
- Timeframe: `1h`
- Interval: `[2021-01-01T00:00:00Z, 2024-01-01T00:00:00Z)`
- Strategy: `donchian_breakout`
- `lookback=20`, `exit_lookback=10`
- `stop_fraction="0.02"`, `target_multiple="2"`, `risk_fraction="0.01"`
- Mode: `research`

Recommended values for owner review (not approved):

- `max_candles`: at least `26,266`; `26,280` covers the complete expected
  population. The proposed `30,000` is safe but larger than required.
- `warmup_bars`: `0` with the current boundary, because `20` warm-up bars
  start at `2020-12-31T04:00:00Z`, before the authorized development interval
  and the policy refuses it. With `warmup_bars=0` the strategy holds for its
  first 20 in-window bars. Alternatively the owner may authorize a later start
  or a wider development bound.

---

## 9. Non-execution confirmation

- No hypothesis record created.
- No experiment registered or submitted.
- No backtest executed.
- No strategy evaluation, validation, walk-forward or OOS.
- No reserved data read (reserved rows stored: 0).
- No paper or live trading enabled.
- No strategy parameter or cost assumption changed.
- No authorization gate weakened.

---

## 10. Remaining owner decisions

1. **Gap policy.** Decide whether the 14 missing bars are legitimate exchange
   outages and, if so, document the policy that lets a run proceed. Until then
   the preflight blocks the experiment.
2. **Warm-up.** Approve `warmup_bars=0` or authorize a later start / wider
   boundary so `warmup_bars=20` fits.
3. **Candle limit.** Approve `max_candles` (recommended `26,280`).
4. **Import the other timeframes** (5m, 15m, 4h) if the research plan needs them.
5. **Stage 3R decisions A–E** remain outstanding and are not supplied by
   Stage 3V.

---

## 11. Non-claims

- Stage 3V does not prove the dataset matches what Binance published; it proves
  the database matches the file.
- Passing synthetic tests are evidence about control logic, not market data.
- The 14 missing bars were not waived, filled, or interpolated.

---

## 12. Final verdict

**READY WITH CONDITIONS** — the development population is imported and
reconciled; the experiment path correctly refuses to run until the 14 missing
bars and the warm-up/limit decisions are resolved.
