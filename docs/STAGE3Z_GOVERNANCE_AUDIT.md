# Stage 3Z — Governance Audit

**VERSION: 3Z.0 — 2026-12-06 — fingerprint: pending**

This audit records what was verified, what remains unverified, and which decisions
are missing. It is a snapshot in time and must be updated if the decision form
is modified.

---

## 1. Verified items

| Category | Item | Evidence |
| --- | --- | --- |
| **Repository** | Branch `main`, HEAD `f8371eb`, clean worktree | `git status --short` |
| | `origin/main` identical to HEAD | `git rev-parse origin/main` |
| | PostgreSQL running, healthy | `docker compose ps postgres` |
| | Database `btcbot`, user `btcbot`, revision `20261206_0013` | `psql -U btcbot -d btcbot -tAc "select current_database(), current_user, current_setting('server_version');"` |
| | 30,634 development rows, 0 reserved rows | `psql -U btcbot -d btcbot -tAc "select count(*) from candles where open_time>='2021-01-01' and open_time<'2024-07-01';"` |
| | 0 hypotheses, 0 experiments, 0 backtests | `psql -U btcbot -d btcbot -tAc "select count(*) from hypotheses; select count(*) from experiments; select count(*) from backtest_runs;"` |
| | Stage 3V import and reconciliation | `docs/STAGE3V_DATASET_IMPORT_AND_RECONCILIATION.md` |
| | 14 missing bars identified exactly | `docs/STAGE3X_EXECUTION_AUTHORIZATION_REQUEST.md` §7.4 |
| | Registration-only capability implemented | `backend/app/services/experiment/service.py` (`register()`, `REGISTERED` state) |
| | 6 registration tests pass | `tests/test_experiment_registration.py` |
| | Ruff and strict MyPy on changed Python | All checks passed |
| | Worktree `HEAD == origin/main` | `git rev-parse HEAD == git rev-parse origin/main` |

---

## 2. Unverified items

| Category | Item | Reason |
| --- | --- | --- |
| **Owner decisions** | A — Hypothesis approval | No explicit owner approval recorded. |
| | B — Hypothesis record creation | No explicit owner approval. |
| | C — Missing-bar policy | No explicit owner approval. |
| | D — Registration-only authorization | Capability implemented; approval not granted. |
| | E — Backtest execution authorization | No execution authorized in any stage. |
| **Technical enforcement** | 14-bar gap policy Option B | BLOCKED: current gate rejects every gap; would require reviewed allow-list change. |
| | `warmup_bars=0` safety | VERIFIED against code: strategy handles own 20-bar warm-up, no boundary crossing. |
| | `max_candles=26,280` selection | VERIFIED: covers expected population; overflow rejected, not truncated. |
| | Registration non-executing | VERIFIED by tests: `test_registration_does_not_invoke_runner`. |
| | `execute_registered()` deny-by-default | VERIFIED: raises `PermissionError` unless `authorized=True` + gate accepts. |
| | Immutable hypothesis/experiment fingerprints | PARTIALLY VERIFIED: code structure exists; no real records created. |
| | Experiment manifest provenance | CODE EXISTS: `service._manifest_record()` builds manifest from selection, policy, preflight. Not tested against real record. |
| | Authorization gate deny-by-default | VERIFIED: `AuthorizationGate()` denies all roles without explicit reference. |

---

## 3. Missing decisions (owner must provide)

| Decision | Required owner response |
| --- | --- |
| A — Hypothesis approval | `[ ] APPROVE   [ ] REJECT   [ ] NEEDS REVISION` |
| B — Immutable hypothesis record creation | `[ ] APPROVE   [ ] REJECT   [ ] NEEDS REVISION` |
| C — Missing-bar policy | `[ ] APPROVE   [ ] REJECT   [ ] NEEDS REVISION` |
| D — Registration-only authorization | `[ ] APPROVE   [ ] REJECT   [ ] NEEDS REVISION` |
| E — Backtest execution authorization | `[ ] APPROVE   [ ] REJECT   [ ] NEEDS REVISION` |

No decision may be inferred from technical readiness, passing tests, or completed milestones.

---

## 4. Audit provenance

| Field | Value |
| --- | --- |
| **Audit version** | `3Z.0` |
| **Date** | `2026-12-06` |
| **Package fingerprint** | `7a0c0ad7ffd33146cf72342b3fe53c9f` (recomputed after decision form is completed) |
| **Prior stage** | `f8371eb` (Stage 3Y baseline) |
| **Related documents** | `docs/STAGE3Z_OWNER_DECISION_FORM.md`, `docs/STAGE3X_EXECUTION_AUTHORIZATION_REQUEST.md`, `docs/STAGE3V_DATASET_IMPORT_AND_RECONCILIATION.md` |

---

## 5. Next steps

1. Owner completes all five decisions in `docs/STAGE3Z_OWNER_DECISION_FORM.md`.
2. Audit fingerprint is recomputed from the completed form.
3. If A–D are approved, the hypothesis record may be created and the experiment registered in `REGISTERED` state.
4. If E is approved, a future stage may authorize backtest execution.
5. No real records or execution may occur until all required approvals are explicitly provided.
