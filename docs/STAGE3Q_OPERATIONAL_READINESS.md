# Stage 3Q — Operational Readiness

**STATUS: INFRASTRUCTURE/READINESS REVIEW — NO REGISTRATION — NO EXECUTION — NO AUTHORIZATION**

This document records the Stage 3Q remediation and readiness assessment for the four prerequisites reported by Stage 3P. No hypothesis or experiment record was created. No backtest, validation, OOS, Gate 2, or Gate 5 operation was performed. No market data was read, decoded, scanned or queried. No database service was started, stopped, reset or migrated. No application code was modified; this stage produced documentation only.

---

## 1. Repository and Governance Reconnaissance

| Item | Value |
| --- | --- |
| Branch | `main` |
| HEAD at review | `1bef6b276cf63687300351812b29b8d86ef7f2b9` |
| origin/main | identical to HEAD |
| Worktree | clean |
| Alembic code head | `20261201_0011` (single linear chain, no branches) |
| Runtime DB revision | not verified — no btcbot PostgreSQL instance is running |

Documents read: `docs/STAGE3P_FINAL_REVIEW.md`, `docs/STAGE3P_FINAL_EXPERIMENT_AUTHORIZATION_PACKAGE.md`, and the Stage 3K–3N acceptance/preflight documents referenced there.

Implementation inspected: `app/models/hypothesis.py`, `app/schemas/hypothesis.py`, `app/schemas/hypothesis_api.py`, `app/repositories/hypothesis.py`, `app/services/hypothesis/{identity,service,assessment,bias,criteria,lifecycle}.py`, `app/api/routes/hypothesis.py`, `app/main.py`, `app/models/experiment.py`, `app/services/experiment/service.py`, `app/api/routes/experiment.py`, `app/schemas/experiment.py`, `app/core/config.py`, `app/core/database.py`, `backend/alembic/env.py`, `backend/alembic/versions/*`, `docker-compose.yml`, `.env.example`, `backend/tests/conftest.py`, and the hypothesis/binding test files.

Stage 3P findings were treated as claims and re-verified against the code. Two of the four were confirmed as stated; two needed correcting in emphasis (below).

---

## 2. Immutable Hypothesis Record Readiness

**Finding: the capability already existed. Stage 3P's blocker was "no record exists", not "no capability exists."**

The hypothesis subsystem is a complete, tested, append-only implementation introduced in Stage 3J and extended by migration `20261129_0010_hypotheses.py`.

### Supported workflow

- `POST /api/v1/hypotheses` — creates the stable `hypothesis_id` and immutable version 1.
- `POST /api/v1/hypotheses/{id}/versions` — appends version `n+1`; cannot overwrite a prior version.
- `POST /api/v1/hypotheses/{id}/links` — append-only evidence link to experiment/run/report.
- `POST /api/v1/hypotheses/{id}/assessments` — immutable criteria assessment.
- `POST /api/v1/hypotheses/{id}/transitions` — conditional lifecycle update plus audit event.
- `GET /api/v1/hypotheses`, `GET /api/v1/hypotheses/{id}` — listing and full detail.

The router is registered in `app/main.py`.

### Required fields

`HypothesisDefinition` requires: `title`, `statement` (≥20 chars), `market`, `instrument_scope`, `timeframe`, `expected_behavior`, `mechanism`, `expected_holding_period`, entry/exit assumptions, `expected_direction`, `expected_performance`, `cost_assumptions`, `risk_assumptions`, and at least one `Criterion`; `research_family` defaults to `unassigned`. The definition is frozen (`ConfigDict(frozen=True)`).

### Immutability and versioning

- The design payload is fingerprinted by `canonical_digest` excluding `created_at`; `hypothesis_id` is derived as `hy_<fingerprint[:32]>`, so identical designs collapse to one ID.
- Version rows are unique on `(hypothesis_id, version)` and on `definition_fingerprint`; `create_revision` requires `version == current_version + 1` and `previous_fingerprint == latest_fingerprint`, and performs a conditional `UPDATE ... WHERE current_version = n` so a concurrent revision cannot be silently overwritten.
- Only `status` on the parent row is mutable; all definitions, links, assessments and lifecycle events are append-only.
- `require_version` re-verifies the stored definition against its fingerprint on every read.

### Linkage to an experiment

`ExperimentSubmission` carries `hypothesis_id` and `hypothesis_version`. At submission, `resolve_hypothesis_binding()` calls `require_version()` and records `hypothesis_definition_fingerprint` on the experiment row. It deliberately ignores hypothesis status — no lifecycle state is treated as authorization. An unknown or mismatched version is rejected before any candle data is loaded.

### Status

No hypothesis record exists in any database (no running database, and creating one is prohibited in this stage). The capability to create one through the supported API is **verified by code inspection and tests**, not by a live write.

---

## 3. PostgreSQL Operational Readiness

### Configuration found

- `app/core/config.py` default: `postgresql+asyncpg://btcbot:btcbot@localhost:5432/btcbot`; `.env.example` matches.
- `docker-compose.yml` defines a `postgres:16-alpine` service with `pg_isready` health check, `postgres_data` named volume, and port `5432`. The `backend` service waits on `depends_on: condition: service_healthy`.
- `alembic/env.py` reads the runtime `DATABASE_URL`; the migration chain is linear and its head is `20261201_0011`.
- Tests use `sqlite+aiosqlite:///:memory:` (`backend/tests/conftest.py`). SQLite is a test-only backend, not a runtime option.

### Current state

`docker ps` shows no btcbot `postgres` container running; `pg_isready` is not installed on the host. PostgreSQL is therefore **not currently available**, but the configuration is not defective: image, volume, port, credentials and health check are all defined and internally consistent. Nothing was started or migrated.

### Exact owner startup procedure

```bash
cd /home/hakbari/projects/btcbot
docker compose up -d postgres          # start only the database
docker compose ps postgres             # expect "healthy"
docker compose exec backend alembic upgrade head   # apply 0001 → 0011 (once)
```

If the backend image is not built, run `docker compose build backend` first, or apply migrations from the host with `DATABASE_URL` exported and `alembic upgrade head` in `backend/`.

### Verification level

Configuration review only. **No runtime PostgreSQL integration test was performed**, and none can be claimed from the SQLite test suite.

---

## 4. Registration-Only Capability

**Finding: not supported, and not implemented in Stage 3Q.**

`POST /api/v1/experiments` maps to `ExperimentOrchestrationService.submit()`, whose own docstring is "Validate, execute and evaluate". It loads candles, computes the dataset fingerprint, and calls `run_backtest(...)`. No endpoint or service method persists a frozen experiment definition without executing. Even a rejected submission persists an `ExperimentRecord` with `status=REJECTED`; there is no code path that only writes a definition.

Implementing this would add a new lifecycle state and a new authorization gate, which the Stage 3Q scope forbids without an owner decision. The design recommendation below is therefore the deliverable.

### Design recommendation (for owner decision, not implemented)

1. **Meaning of registration.** Registration should create one immutable `ExperimentRecord` in a new `REGISTERED` state that carries the configuration, configuration fingerprint, dataset fingerprint, strategy identity, hypothesis binding and cost assumptions — and nothing else.
2. **Separation from execution.** A separate endpoint, e.g. `POST /api/v1/experiments/{id}/execute`, should transition `REGISTERED → QUEUED` and only then call `run_backtest`. `POST /api/v1/experiments` should be split or re-versioned so its current execute-on-submit behaviour is explicit.
3. **Governing gates.** Registration should require only the hypothesis binding check (no new authorization). Execution should require its own explicit approval record; `allowed_modes = ("research",)` and the validation/OOS deny-by-default gates must remain untouched.
4. **Idempotency and provenance.** The existing `idempotency_key` and `configuration_fingerprint` should be computed at registration; a re-registration of an identical definition should return the existing record, while execution should always mint a distinct run (the existing `replay` semantics).
5. **Visibility before execution.** The registered record must expose: exact configuration, dataset fingerprint, strategy source SHA-256, cost assumptions, hypothesis ID/version/fingerprint, and a statement that registration is not execution approval.

Implementing this requires an owner decision on the lifecycle and gate design; Stage 3Q stops at the recommendation.

---

## 5. Strategy Source Identity Discrepancy

| Value | Source |
| --- | --- |
| `263be88a648b8bee1a9ff6fb832ff4c22e0c790ec98db4e30755800007df042c` | `baselines.py` at commit `2b391b9` (pre-Stage 3O) |
| `6374b66e450b6eb8c82f5f238d56cdd81b024629af2e0b069847922da6a960a2` | `baselines.py` at `4cb5ae7` (Stage 3O) and current HEAD |

The change is **legitimate**: Stage 3O commit `4cb5ae7` registered strategies with declared `decimal_parameters`, which edited `baselines.py`. It is a real source change, not a provenance inconsistency. The old hash appears in `docs/STAGE3M_STRATEGY_AND_PARAMETER_COMPATIBILITY.md`, `docs/STAGE3N_OWNER_AUTHORIZATION_REQUEST.md`, `docs/STAGE3N_EXPERIMENT_PREFLIGHT.md` and `docs/STAGE3N_FINAL_ACCEPTANCE.md` — all of which were accurate when written and remain historical records; they must not be rewritten. The Stage 3P documents already record the current hash and mark the old one stale.

`strategy_identity()` captures the source SHA-256 at run time, so any future experiment records the exact source it executed. Registration-only, when designed, must capture the same identity at freeze time and reject execution if the source changed afterwards.

---

## 6. Implementation Changes

**No application code, schema, migration, configuration or governance change.** The four areas were resolved by verification, not by rebuilding. Stage 3Q did add one focused, read-only test module, `backend/tests/test_stage3q_operational_invariants.py`, that locks the reviewed invariants: no registration-only state or endpoint, deny-by-default authorization, hypothesis binding independent of lifecycle status, append-only hypothesis versions, PostgreSQL compose/settings agreement, and deterministic strategy source identity. The tests use SQLite in-memory or static inspection only; they start no service and access no market data.

The four areas were resolved as follows:

| Area | Outcome |
| --- | --- |
| Hypothesis persistence | Capability already exists, tested, immutable and versioned — documented, not rebuilt |
| PostgreSQL | Configuration sound, service not running — owner startup steps documented, nothing started |
| Registration-only | Not supported — design recommendation delivered, not implemented |
| Strategy source identity | Legitimate Stage 3O source change — historical records left intact |

---

## 7. Tests Run

Single-worker, SQLite-only, no database service, run as bounded groups:

```
cd backend && ../.venv/bin/python -m pytest \
  tests/test_stage3q_operational_invariants.py tests/test_hypothesis_core.py \
  tests/test_hypothesis_repository.py tests/test_hypothesis_api.py \
  tests/test_experiment_hypothesis_binding.py \
  -q -p no:cacheprovider
→ 25 passed

../.venv/bin/python -m pytest tests/test_validation_authorization.py \
  tests/test_evaluation_config.py tests/test_evaluation_service.py \
  -q -p no:cacheprovider
→ 45 passed

../.venv/bin/python -m pytest tests/test_migrations.py -q -p no:cacheprovider
→ 14 passed (isolated temporary SQLite databases only)

../.venv/bin/python -m pytest tests/test_provenance_strategy.py \
  tests/test_provenance_manifest.py -q -p no:cacheprovider
→ 9 passed
```

Total: **93 passed**. These cover immutable/versioned hypothesis records, append-only revisions, API creation/retrieval, experiment-to-hypothesis binding, deny-by-default authorization and research-only evaluation defaults, migration/schema consistency against isolated temporary databases, and strategy provenance identity. They do **not** exercise PostgreSQL. The remainder of the suite was not run; no application code changed.

---

## 8. Remaining Owner-Side Steps

1. Start PostgreSQL with the documented `docker compose` command and confirm `healthy`.
2. Apply migrations `0001 → 0011` once with `alembic upgrade head` (never against an existing persistent database without a backup).
3. Create the proposed hypothesis record through `POST /api/v1/hypotheses` with the unchanged Stage 3K statement and null hypothesis; record the returned `hypothesis_id`, version and fingerprint in the Stage 3P approval package.
4. Decide whether a registration-only lifecycle is required; if yes, authorize that design as separate implementation work.
5. Resolve the remaining Stage 3P governance items (market approval, cost assumptions, warm-up, minimum trade count, interval).
6. Only then issue an explicit execution authorization.

Alembic head, hypothesis tests and the registration/execution boundary are verified. PostgreSQL runtime readiness, the hypothesis record, and the registration-only design are **not** verified and remain prerequisites.
