# Stage 3R — Final Review

**STATUS: READ-ONLY GOVERNANCE REVIEW — NO EXECUTION — NO AUTHORIZATION**

This review verifies the Stage 3P and Stage 3Q claims against the current code and
records whether the Stage 3R owner decision package is ready. No hypothesis or
experiment record was created. No market data was read, scanned, decoded or
queried. No persistent service was started, stopped, reset or migrated. No
strategy parameter, cost assumption, threshold or authorization gate was changed.

---

## 1. Repository State

| Item | Value |
| --- | --- |
| Branch | `main` |
| Review base HEAD | `852692238a218ee1e758eeef662ef05e3e88e817` |
| `origin/main` at review base | identical to HEAD |
| Worktree at review base | clean |
| Stage 3R docs | committed after the review base in small increments |
| Alembic code head | `20261201_0011` (single head) |
| Runtime PostgreSQL revision | not verified — no btcbot PostgreSQL instance is running |
| Stage 3Q final acceptance | `READY WITH CONDITIONS` |
| Stage 3R scope | documentation, code inspection, synthetic-fixture tests |

---

## 2. Method

Stage 3R read the Stage 3P authorization package and review, the Stage 3Q
operational readiness and acceptance documents, and the Stage 3K/3N/3O proposal
and readiness documents. It then inspected the current implementation rather
than relying on those documents:

- hypothesis model, schemas, identity, lifecycle, repository, service, and API;
- experiment schema, model, orchestration service, repository, and API;
- decimal canonicalization, strategy registry, adapter, and baseline strategy;
- dataset manifest, candle loader, dataset identity, and strategy identity;
- Docker Compose, application settings, Alembic environment and revision chain;
- the existing synthetic-fixture test coverage.

Two test groups were re-run with `-o addopts=""` so the pass counts were visible.
No test used market data, a persistent database, or a running service.

---

## 3. Stage 3P Claim Verification

| # | Stage 3P claim | Current verification | Verdict |
| --- | --- | --- | --- |
| 1 | No hypothesis record exists and no binding has been applied | No record was created in Stage 3R; the hypothesis API and append-only service exist and were inspected. Runtime database rows could not be inspected because PostgreSQL is not running. | **Confirmed for this work; runtime absence not re-queried** |
| 2 | The current codebase has no registration-only operation | `EXPERIMENT_STATES` has no `REGISTERED`; `ExperimentOrchestrationService` has no `register()`; `POST /api/v1/experiments` calls `submit()`, which loads candles, calls `run_backtest()`, and evaluates. A rejected submission still persists a rejected record. | **Confirmed** |
| 3 | Decimal transport is unresolved and blocks the proposal | Stage 3O implemented `canonical_decimal_string()`, registry `decimal_parameters`, and adapter conversion to `Decimal` before strategy construction. `donchian_breakout` declares `stop_fraction`, `target_multiple`, and `risk_fraction`. The Stage 3P blocker is stale. | **Resolved by later code; Stage 3P statement is stale** |
| 4 | Current strategy source SHA-256 is `6374b66e…` | `sha256sum backend/app/services/backtest/baselines.py` returns `6374b66e450b6eb8c82f5f238d56cdd81b024629af2e0b069847922da6a960a2`. However, `strategy_identity("donchian_breakout").source_sha256`, which is what a run manifest records, returns `caff67ce7bcf89a1f8e39fa31af4e1f322e8a91be44ec76feb0f6d242539745d`. | **Partially correct: file hash vs runtime function-source hash** |
| 5 | Pre-Stage 3O hash `263be88a…` is stale | Stage 3O commit `4cb5ae7` edited `baselines.py` to declare decimal parameters; the old hash is historical. | **Confirmed stale** |
| 6 | PostgreSQL is unavailable and runtime revision is unverified | No btcbot PostgreSQL container is running; no connection or migration was attempted. Compose and settings are internally consistent, and the Alembic code head is `20261201_0011`. | **Confirmed** |
| 7 | The dataset file is `backend/data/datasets/BTCUSDT-1h-20210101-20260901.json` with manifest SHA-256 `52e9ce9b…` | `backend/data/datasets/manifest.json` contains the 1h entry with 49,642 bars, 7 gaps, 14 missing bars, and SHA-256 `52e9ce9b8924bbcb9ed9c69a25017ec5547f7dce6dc79fd70657d9cc7ea8fe69`. Candle files are git-ignored; only the manifest is tracked. | **Confirmed for the file; not evidence of database rows** |
| 8 | Hypothesis binding ignores lifecycle status and resolves the exact version before candle access | `resolve_hypothesis_binding()` calls `require_version()` and deliberately ignores status; `submit()` resolves it before `load_candle_selection()`. | **Confirmed** |
| 9 | Warm-up is not automatically excluded in the simple development path | No warm-up exclusion appears in the backtest, experiment, or evaluation path inspected. The strategy itself returns `HOLD` until `lookback + 1` bars. | **Confirmed** |
| 10 | No validation/OOS execution path is authorized | `EvaluationConfig.allowed_modes` remains `("research",)`; the authorization gate remains deny-by-default. | **Confirmed** |

The most consequential Stage 3P corrections are item 3 (the decimal blocker was
fixed after Stage 3P) and item 4 (the file hash and the runtime source hash are
different identifiers for the same reviewed source).

---

## 4. Stage 3Q and Current-Code Verification

| Claim or invariant | Verification | Verdict |
| --- | --- | --- |
| Hypothesis records are immutable and versioned | `HypothesisDefinition` is frozen; version rows are unique on `(hypothesis_id, version)` and fingerprint; `create_revision()` requires `version == current_version + 1` and the previous fingerprint; only parent lifecycle status is mutable. | **Confirmed** |
| Hypothesis API surface exists | `POST /api/v1/hypotheses`, `GET /api/v1/hypotheses`, `GET /api/v1/hypotheses/{id}`, `POST /{id}/versions`, `POST /{id}/links`, `POST /{id}/assessments`, `POST /{id}/transitions`. | **Confirmed** |
| Experiment binding is traceability, not authorization | `ExperimentSubmission` requires `hypothesis_id` and `hypothesis_version` together; `resolve_hypothesis_binding()` records the exact fingerprint and ignores lifecycle status. | **Confirmed** |
| No registration-only state or method | No `REGISTERED` state, no `register()` method, no registration/execute route; POST executes synchronously. | **Confirmed** |
| No experiment update route | The experiment router exposes submit, batch, compare, list, detail, status, result, curves, evaluation, verification, and cancel. There is no `POST /api/v1/experiments/{id}` update route, despite the Stage 3O workflow description. | **Stage 3O description is inaccurate** |
| Research-only evaluation default | `EvaluationConfig().allowed_modes == ("research",)`. | **Confirmed** |
| Authorization gate is deny-by-default | `AuthorizationGate().authorize(role)` returns `allowed=False` for development, validation, test, and OOS roles; an invented token returns `not_authorized`. | **Confirmed** |
| PostgreSQL configuration is internally consistent | Compose defines `postgres:16-alpine`, database/user/password `btcbot`, port `5432`, `pg_isready` health check, named volume, and backend `service_healthy` dependency. Application and `.env.example` agree on `postgresql+asyncpg://btcbot:btcbot@localhost:5432/btcbot`. | **Confirmed by inspection** |
| Runtime PostgreSQL readiness | No btcbot PostgreSQL instance is running; no connection, revision check, migration, or row query was performed. SQLite tests are not PostgreSQL evidence. | **Not verified** |
| Strategy identity is deterministic and source-derived | `strategy_identity()` hashes `inspect.getsource(factory)`, records module/qualname/version/contract, and leaves the hash null when source is unavailable. | **Confirmed; value differs from file hash** |
| Decimal transport is deterministic | Canonical strings are validated before conversion; `donchian_breakout` declares the three decimal parameters; the adapter converts them to `Decimal` before construction. | **Confirmed** |

### Stage 3O document correction

`docs/STAGE3O_REGISTRATION_READINESS.md` contains two claims that the current
code does not support:

1. It says `POST /api/v1/experiments` creates a `DRAFT` record without loading
   candles or executing. The current `submit()` path loads candles and executes.
2. It describes a `POST /api/v1/experiments/{id}` update step. No such route
   exists.

Stage 3P corrected the first claim. Stage 3R records both corrections here. The
Stage 3O document remains a historical record and is not rewritten.

---

## 5. Findings Requiring Owner Attention

### F1 — `max_candles` would truncate the proposed interval

`ExperimentSubmission.max_candles` defaults to `5000`. The loader orders the
bounded window by `open_time DESC`, applies `LIMIT max_candles`, then reverses
the result. A value smaller than the number of stored bars therefore selects the
most recent rows and drops the earlier part of the interval.

The proposed interval is three years, or 26,280 hourly bars before gaps. With
the default 5,000, the run would not cover `[2021-01-01, 2024-01-01)`. The owner
must set `max_candles` explicitly before decision D can authorize the intended
full-interval run. Stage 3R recommends `30000` as an operational value, not a
strategy change.

### F2 — The runtime source is the database, not the dataset JSON

The experiment path reads candles through `MarketDataRepository.list_candles()`
from the database. The dataset file and its manifest identify a file; they do
not prove that the database contains the same rows. The owner must verify
database data presence and provenance for the selected interval before D.

### F3 — Two strategy source identifiers exist

- File-level SHA-256 of `backend/app/services/backtest/baselines.py`:
  `6374b66e450b6eb8c82f5f238d56cdd81b024629af2e0b069847922da6a960a2`.
- Runtime `strategy_identity().source_sha256` for `donchian_breakout`:
  `caff67ce7bcf89a1f8e39fa31af4e1f322e8a91be44ec76feb0f6d242539745d`.

The manifest records the second value because it hashes the strategy source
captured by `inspect.getsource()`. Any authorization packet or review should
label which identifier it means rather than treating them as interchangeable.

### F4 — Stage 3O's registration-only claim is false

The code has no freeze-only registration path and no experiment update route.
The owner should not rely on the Stage 3O workflow when deciding C or D.

### F5 — The BTCUSDT substitution is still unapproved

The original Stage 3K hypothesis named BTC/IRT. Stage 3N selected BTCUSDT as the
available market. The hypothesis statement was changed to BTCUSDT, but the owner
has not explicitly approved the instrument substitution. Decision A includes
that approval.

### F6 — A criterion set must be frozen with the hypothesis

The hypothesis schema requires at least one criterion. Prior documents propose
a `>= 30` closed-trade interpretability floor and a positive mean net `R`
reading, but these are not owner-approved thresholds. Decision A must settle the
criterion content before B can create a valid record.

### F7 — Registration-only is not a prerequisite for D unless the owner says so

C1/C3 leaves D on the existing execute-on-submit path. C2 creates a separate
implementation project and does not itself authorize D. The owner should not
read C2 as an execution approval.

---

## 6. Decision Readiness

| Decision | Package status | What the owner must supply |
| --- | --- | --- |
| **A — Hypothesis approval** | Ready for decision | A1, A2 with changes, or A3; include the criterion basis and BTCUSDT substitution decision |
| **B — Hypothesis record creation** | Ready for decision, blocked by A and E | B1, B2, or B3 |
| **C — Registration-only support** | Ready for decision | C1, C2, or C3; C2 is separate implementation work, not execution approval |
| **D — Backtest execution** | Ready for decision, blocked by A, B, E, explicit `max_candles`, and database data verification | D1 with a `max_candles` value, D2 with changes, or D3 |
| **E — PostgreSQL startup/migration** | Ready for decision | E1, E2 with backup confirmation, or E3 |

No decision has been selected. The package does not imply approval of any
option. The five decisions are independent and must be answered separately.

---

## 7. Verification Commands and Test Evidence

### Repository and code checks

| Check | Result |
| --- | --- |
| `git branch --show-current` | `main` |
| `git rev-parse HEAD` / `origin/main` at review base | identical (`8526922…`) |
| `git status --short` at review base | empty |
| `sha256sum backend/app/services/backtest/baselines.py` | `6374b66e…` |
| `strategy_identity("donchian_breakout").source_sha256` | `caff67ce…` |
| `alembic heads` | `20261201_0011 (head)` |
| Dataset manifest 1h entry | `52e9ce9b…`, 49,642 bars, 7 gaps, 14 missing |
| `docker ps` | no btcbot PostgreSQL container; unrelated containers only |
| PostgreSQL connection | not attempted; no btcbot service running |

### Synthetic-fixture tests re-run

Group 1 included the Stage 3Q invariant tests, hypothesis core/repository/API,
hypothesis binding, and decimal canonicalization:

```text
cd backend && ../.venv/bin/python -m pytest \
  tests/test_stage3q_operational_invariants.py tests/test_hypothesis_core.py \
  tests/test_hypothesis_repository.py tests/test_hypothesis_api.py \
  tests/test_experiment_hypothesis_binding.py tests/test_decimal_canonical.py \
  -q -p no:cacheprovider -o addopts=""
→ 50 passed
```

Group 2 included authorization, evaluation, migrations, and provenance:

```text
../.venv/bin/python -m pytest tests/test_validation_authorization.py \
  tests/test_evaluation_config.py tests/test_evaluation_service.py \
  tests/test_migrations.py tests/test_provenance_strategy.py \
  tests/test_provenance_manifest.py \
  -q -p no:cacheprovider -o addopts=""
→ 68 passed
```

Total: **118 passed**. The Stage 3Q 93-test set is a subset; Stage 3R added the
25 decimal tests to the same run. All tests used SQLite in-memory or isolated
temporary SQLite files and synthetic fixtures. No test read market data, used a
persistent database, started a service, or performed validation/OOS.

The previously reported Stage 3Q result of 93 passed is consistent with this
run. The wider suite was not executed because no application code changed.

---

## 8. Changes and Boundaries

### Files added by Stage 3R

- `docs/STAGE3R_OWNER_DECISION_PACKAGE.md` — the five separate owner decisions.
- `docs/STAGE3R_FINAL_REVIEW.md` — this verification and readiness review.

No application code, schema, migration, configuration, test behavior, strategy
parameter, cost assumption, threshold, or authorization gate was changed. No
historical document was rewritten.

### Explicit confirmations

During Stage 3R:

- no hypothesis record was created;
- no experiment was registered, submitted, or executed;
- no backtest, validation, walk-forward, OOS, Gate 2, or Gate 5 operation was
  performed against market data;
- no market-data file, dataset, database candle table, or reserved interval was
  read, scanned, decoded, or queried;
- no PostgreSQL service was started, stopped, reset, or migrated;
- no paper or live trading was enabled;
- no strategy parameter, cost assumption, threshold, or authorization gate was
  changed;
- no profitability, edge, robustness, or deployment claim was made.

### Residual unverified items

These are owner-side or runtime items, not claims that Stage 3R proved:

1. The runtime PostgreSQL revision and schema state.
2. The presence, identity, and provenance of the BTCUSDT `1h` rows in the
   database for the selected interval.
3. The exact number and location of dataset gaps inside the selected interval,
   which would require reading the data.
4. The owner's approval of the hypothesis, BTCUSDT substitution, criteria, costs,
   and the explicit `max_candles` value.
5. The owner's choice on registration-only support and database startup.

---

## 9. Final Decision

Stage 3R verified the Stage 3P and Stage 3Q claims against the current code,
corrected the stale decimal blocker and the inaccurate Stage 3O registration-only
description, identified the file-hash versus runtime source-hash distinction,
and found the `max_candles` truncation issue before any execution.

The owner decision package is complete and internally consistent. The five
decisions are separately stated and separately answerable. Execution is still
**not authorized**: decision D remains blocked by the unresolved owner choices,
the explicit `max_candles` value, PostgreSQL readiness, and database data
verification.

This review does not authorize any operation and does not itself select any
option. It is ready for the owner's five separate decisions.

READY FOR OWNER DECISIONS

