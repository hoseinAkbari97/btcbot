# Stage 3Q — Final Acceptance

**DECISION: READY WITH CONDITIONS**

Technical readiness work is complete for this scope, but concrete prerequisites remain before the proposed experiment can be registered or executed. This decision is **not** authorization to register, execute, or access any data.

---

## 1. Repository State and Commit

| Item | Value |
| --- | --- |
| Branch | `main` |
| HEAD at review | `1bef6b276cf63687300351812b29b8d86ef7f2b9` |
| origin/main at review | `1bef6b276cf63687300351812b29b8d86ef7f2b9` |
| Worktree at review | clean |
| Stage 3Q docs commit | `bb1e710` (adds the two Stage 3Q documents) |
| Verified test state | `676aa07` (final test commit; re-run after import sort and docstring fix) |
| Alembic code head | `20261201_0011` (linear, single head) |

### Changed files

- `docs/STAGE3Q_OPERATIONAL_READINESS.md` (new; updated with test evidence)
- `docs/STAGE3Q_FINAL_ACCEPTANCE.md` (new; updated with test evidence)
- `backend/tests/test_stage3q_operational_invariants.py` (new, read-only invariant tests)

No application, schema, migration, configuration or governance file was modified.

---

## 2. Commands Executed and Actual Results

| Command | Result |
| --- | --- |
| `git branch --show-current` | `main` |
| `git rev-parse HEAD` / `origin/main` | identical (`1bef6b2…`) |
| `git status --short` | empty (clean) |
| Alembic revision chain inspection (version files) | single linear chain, head `20261201_0011` |
| `docker ps` | no btcbot `postgres` container; configuration-only check |
| `sha256sum backend/app/services/backtest/baselines.py` | `6374b66e…` |
| `git show 2b391b9:…/baselines.py \| sha256sum` | `263be88a…` |

### Tests

All runs were single-worker and SQLite-in-memory or static inspection only:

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
→ 14 passed (temporary SQLite files only)

../.venv/bin/python -m pytest tests/test_provenance_strategy.py \
  tests/test_provenance_manifest.py -q -p no:cacheprovider
→ 9 passed
```

Total: **93 passed**. Only these groups were run. The wider suite was **not** executed, because no application code changed. No result in this document claims the full suite passed.

---

## 3. Database Verification Level

- **Configuration:** verified by inspection (`docker-compose.yml`, `.env.example`, `app/core/config.py`, `alembic/env.py`). A static invariant test also asserts the image, credentials, `pg_isready` health check, named volume, port, backend `service_healthy` dependency, and host/container URL agreement. It does not connect to a database.
- **Alembic chain:** verified with `alembic heads`; a single head `20261201_0011`. Migration tests applied the chain to isolated temporary SQLite files only.
- **Runtime:** **not verified.** `docker ps` showed no btcbot PostgreSQL container, and none was started. No migration was applied to any persistent database, no connection attempted against production, and no record inserted. SQLite test results are not evidence of PostgreSQL readiness.

---

## 4. Authorization and Data-Access Boundaries

- Validation/OOS authorization remains deny-by-default; `app/services/evaluation/config.py` keeps `allowed_modes = ("research",)`. No gate was modified.
- Hypothesis creation and experiment binding do not grant authorization; `resolve_hypothesis_binding()` ignores lifecycle status.
- No endpoint creates a run without going through `submit()` → `run_backtest()`; no execution bypass was introduced.
- No registration-only path exists; the design recommendation in Stage 3Q is documentation, not implemented capability. A read-only invariant test asserts there is no `REGISTERED` state, no `register` service method, and no registration/execute route, and it pins the expected experiment POST surface.
- The Stage 3P owner decision remains open; this document does not imply approval.

### Confirmation

It is confirmed that during Stage 3Q:

- no hypothesis record was created;
- no experiment was registered;
- no experiment or research backtest, validation, walk-forward, OOS, Gate 2 or Gate 5 was executed; the only strategy execution occurred inside existing synthetic-fixture unit tests in ephemeral in-memory SQLite, never against market data;
- no market-data file or dataset was read, decoded, scanned or queried;
- no reserved data interval was accessed;
- no database service was started, stopped, reset or migrated;
- no strategy parameter, cost assumption, threshold or authorization gate was changed;
- no paper or live trading was enabled.

---

## 5. Remaining Conditions

1. PostgreSQL is not running; start it and apply migrations per the documented owner procedure.
2. No immutable hypothesis record exists; create it through the supported API with the unchanged Stage 3K statement.
3. Registration-only is not implemented; the owner must decide whether to authorize that design.
4. Stage 3P governance decisions (market, costs, warm-up, minimum trade count, interval) remain open.

---

## 6. Final Readiness Decision

**READY WITH CONDITIONS**

The four Stage 3P prerequisites were assessed. Hypothesis persistence proved to be an existing, tested, immutable capability rather than a missing one; the PostgreSQL configuration is sound but the service is not running; registration-only is unsupported and now has a documented design recommendation; the strategy hash difference is a legitimate Stage 3O source change. Technical readiness within the permitted read-only scope is complete. Execution readiness is not, pending the conditions in Section 5.
