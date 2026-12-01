# Stage 3K research readiness audit

**Status:** Audit only. **No real experiment, validation, OOS, Gate 2, Gate 5, backtest execution, restricted data access, or authorization change was performed.**

## 1. Repository state

| Item | Observed value | Evidence |
| --- | --- | --- |
| Branch | `main` | `git rev-parse --abbrev-ref HEAD` |
| HEAD | `5a00f2528dba92d61bafc7515ad860b3496f4cba` | `git rev-parse HEAD` |
| origin/main | `5a00f2528dba92d61bafc7515ad860b3496f4cba` | `git rev-parse origin/main` |
| Worktree at audit start | Clean | `git status --short` returned no output |
| Alembic head (code) | `20261129_0010 (head)` | `cd backend && ../.venv/bin/alembic heads` |
| Alembic current (runtime DB) | Not verifiable in this environment | `alembic current` failed with PostgreSQL connection refused (`127.0.0.1:5432`); no DB was started |
| Stage 3J implementation | Present at HEAD | `docs/STAGE3J_FINAL_ACCEPTANCE.md`, hypothesis models/schemas/services/API/UI/tests present |
| Stage 3J acceptance | PASS, framework-only | `docs/STAGE3J_FINAL_ACCEPTANCE.md` |

## 2. Governance and authorization boundary (unchanged)

Read-only audit confirmed these constraints remain in repository records and code paths:

- Gate 0: NOT PASSED. Gate 1: PASSED for research leg only. Gates 2–6: NOT AUTHORIZED (Stage 3J acceptance, Stage 3I audit/acceptance, governance docs).
- Validation/OOS access: deny-by-default. `app.services.validation.authorization.AuthorizationGate` returns unavailable/not_authorized/revoked/invalid unless an injected provider returns an explicit active record covering role; `backend/app/api/routes/validation.py` instantiates no provider.
- No validation/OOS date split fixed. Authorized research block remains `[2021-01-01T00:00:00Z, 2024-07-01T00:00:00Z)`. Reserved interval `[2024-07-01T00:00:00Z, 2026-09-01T00:00:00Z)` remains undecoded and was not accessed.
- Stage 3K performed no authorization, gate, threshold, or data-access changes.

## 3. Capability inventory

Statuses: **Verified** = code path and relevant tests/docs inspected and connected; **Partially verified** = implementation exists but audit found limitation/gap or could not verify end-to-end without execution; **Not implemented** = absent; **Blocked by authorization** = cannot be exercised; **Not assessable** = cannot confirm from read-only inspection.

| Capability | Implementation location | Existing tests | Verified status | Remaining limitation |
| --- | --- | --- | --- | --- |
| Strategy registration/contract | `backend/app/services/backtest/registry.py`, `strategy/contract.py`, `strategy/capabilities.py`, `strategy/adapter.py` | `test_backtest_registry.py`, `test_strategy_architecture.py` | Partially verified | New-style decision strategies and legacy callables coexist; runtime behavior not executed in this audit. |
| Strategy baselines | `backend/app/services/backtest/baselines.py` | `test_backtest_baselines.py` | Partially verified | Baselines exist as controls; no research hypothesis execution performed. |
| Backtest engine execution | `backend/app/services/backtest/engine.py` | `test_backtest_engine.py`, `test_backtest_costs.py`, `test_backtest_risk.py` | Partially verified | Rich simulation logic present; audit did not run a fresh backtest. |
| Backtest orchestration/runner | `backend/app/services/backtest/runner.py` | `test_backtest_api.py`, experiment tests | Partially verified | Loads bounded candles, prepares strategy, runs engine, computes metrics; stores legacy 16-char `dataset_version` alongside Stage 3H manifests. |
| Experiment definition/orchestration | `backend/app/services/experiment/service.py`, `schemas/experiment.py`, `models/experiment.py`, `api/routes/experiment.py` | `test_experiment_pipeline.py`, `test_experiment_curves.py` | Partially verified | Immutable config/fingerprint/idempotency present; experiment config has no hypothesis link field. |
| Accounting model/ledger persistence | `backend/app/services/accounting/model.py`, `models/backtest.py`, `repositories/backtest.py`, `evaluation/reconciliation.py` | `test_accounting_persistence.py`, `test_accounting_reconciliation.py` | Partially verified | Versioned accounting model exists; historical rows may be unknown by design. |
| Equity curve persistence | `BacktestEquityPointRecord`, repository iterators, experiment curve endpoints | `test_accounting_persistence.py`, `test_experiment_curves.py` | Partially verified | Engine curve and realized curve endpoints exist; audit did not inspect live rows. |
| Evaluation reports/evidence | `backend/app/services/evaluation/*`, `models/evaluation.py` | `test_evaluation_*.py` | Partially verified | Read-only evaluation, evidence levels, reconciliation, sensitivity present; no report generated in audit. |
| Comparison | `backend/app/services/backtest/comparison.py`, experiment compare endpoint | `test_backtest_comparison.py` | Partially verified | Comparison rejects incompatible assumptions; not executed. |
| Dataset provenance/fingerprint | `backend/app/services/provenance/dataset.py`, `runner.load_candle_selection` | `test_provenance_dataset.py`, `test_provenance_market_data.py` | Partially verified | Stage 3H 64-hex dataset identity exists; runner also computes legacy 16-char content hash. |
| Run manifests | `backend/app/services/provenance/manifest.py`, `models/provenance.py`, `repositories/provenance.py` | `test_provenance_manifest.py`, `test_manifest_repository.py` | Partially verified | Immutable manifests persisted; old runs may have no manifest by design. |
| Verification | `backend/app/services/provenance/verification.py`, `api/routes/experiment.py` verify endpoint | `test_provenance_*.py`, `test_verification_api.py` | Partially verified | Read-only verification exists; current DB state unavailable. |
| Temporal validation plans/folds/gate | `backend/app/services/validation/*`, `schemas/validation.py`, `api/routes/validation.py` | `test_validation_*.py` | Partially verified | Deny-by-default and partition controls present; execution blocked/not exercised. |
| Hypothesis lifecycle/versioning | `backend/app/services/hypothesis/*`, `models/hypothesis.py`, `api/routes/hypothesis.py` | `test_hypothesis_*.py` | Partially verified | Append-only versions/links/assessments present; not end-to-end executed in audit. |
| Frontend research workflow | `frontend/src/pages/*`, `frontend/src/App.tsx` | frontend tests/build previously green in Stage 3J | Partially verified | UI exists; no browser/manual UX audit performed. |

## 4. Readiness assessment

### A. Strategy execution integrity

**Observed:** The registry supports explicit registration, fresh instance creation, and both legacy callable and decision-strategy contracts (`registry.py`, `strategy/adapter.py`, `strategy/contract.py`, `strategy/capabilities.py`). `StrategyContext`/`DecisionContext` are read-only views; engine owns fills/costs/risk/accounting. Capability validation rejects unsupported environment requirements before run. Fresh instances are created per run.

**Gaps/limits:** Audit did not execute strategies. Legacy and decision contracts increase surface area; callers must ensure they use the prepared path consistently. Stateful strategy isolation is by fresh instance convention—adequate for in-process research, not a distributed execution guarantee.

**Status:** Partially verified.

### B. Data integrity

**Observed:** Runner loads bounded candle selections through `MarketDataRepository`, computes Stage 3H `DatasetIdentity` and a legacy `dataset_fingerprint`. Provenance verification compares recorded selections read-only and is bounded. Market data foundation and provenance tests exist.

**Gaps/limits:** No restricted data inspected. Legacy 16-char `dataset_version` remains on run records/manifests alongside 64-hex Stage 3H identity; consumers must not confuse them. Runtime DB was unavailable, so current data availability/gaps could not be inspected. Verification reports unavailable/changed/corrupted states but cannot repair missing data.

**Status:** Partially verified; live data state blocked/unavailable.

### C. Accounting integrity

**Observed:** Versioned accounting model (`ACCOUNTING_MODEL_VERSION=3g.0`), persisted trades/equity points, reconciliation module, and accounting tests exist. Engine liquidates open positions at end of data (per engine docstring/read section) and tracks cash/equity/PnL/cost components.

**Gaps/limits:** Audit did not run reconciliation on a fresh run. Historical pre-3G rows may have unknown fields by design. Any research use must treat unknown accounting provenance as a limitation, not infer it.

**Status:** Partially verified.

### D. Evaluation integrity

**Observed:** Evaluation service is read-only over persisted runs, checks provenance, reconciles accounting, computes performance/trade/tail/sensitivity/robustness/Monte Carlo evidence with explicit config and evidence levels. Tests cover evidence, metrics, Monte Carlo, robustness, service.

**Gaps/limits:** No evaluation executed. Statistical sufficiency and uncertainty remain interpretation-sensitive; evidence levels are not profitability proof. Peer/comparison and selection-bias controls are descriptive, not causal corrections.

**Status:** Partially verified.

### E. Temporal validation integrity

**Observed:** Validation schemas/services enforce ordered half-open partitions, walk-forward config bounds, purge/embargo/warm-up exclusions, gap warnings, partition-scoped loader, post-plan dataset checks, trade-boundary checks, and deny-by-default authorization. Validation routes expose inspection and only permitted fold execution.

**Gaps/limits:** All OOS/validation execution is blocked by authorization and was not run. Production has no authorization provider. Runtime behavior under real authorization records is not assessable in this environment.

**Status:** Partially verified; execution blocked by authorization.

### F. Hypothesis and experiment integrity

**Observed:** Stage 3J adds immutable hypothesis versions, append-only links/assessments/events, lifecycle transitions, stale-assessment rejection, verified-link requirements for support, transparent criteria/contradictions, and selection-bias diagnostics. Experiment definitions are immutable and fingerprinted.

**Gaps/limits:** Experiments do not carry `hypothesis_id` in `ExperimentSubmission`/configuration; linkage is post-hoc through hypothesis link records. This is workable but allows experiments to exist without hypothesis intent. Hypothesis assessment depends on persisted report metric paths and verification states; it cannot compensate for poor experiment design.

**Status:** Partially verified.

### G. Research usability

**Observed:** Frontend includes Experiments, compare, detail, Validation, Hypotheses pages. Hypothesis page exposes versions, criteria, links, assessments, alternatives, warnings, and compare link. APIs expose bounded lists/details.

**Gaps/limits:** No live UX test. Usability for a first controlled experiment still requires disciplined operator behavior: creating hypothesis before experiment, linking artifacts, recording alternatives/rejections. The UI does not force that workflow.

**Status:** Partially verified.

## 5. Audit checks performed

| Check | Command | Result | Exit |
| --- | --- | --- | ---: |
| Repository state | `git status --short`, `git rev-parse --abbrev-ref HEAD`, `git rev-parse HEAD/origin/main` | Clean, main, synced at 5a00f25 | 0 |
| Alembic heads | `cd backend && ../.venv/bin/alembic heads` | `20261129_0010 (head)` | 0 |
| Alembic current | `cd backend && ../.venv/bin/alembic current` | PostgreSQL connection refused; runtime DB unavailable | 1 |
| Backend test collection sanity | ` .venv/bin/python -m pytest --collect-only -q backend/tests` (earlier) | 939 tests collected | 0 |

No tests were run beyond read-only collection/head checks because this stage is audit/proposal only and full suite was already green at Stage 3J acceptance.

## 6. Preliminary readiness decision

**READY WITH CONDITIONS** — pending completion of blocker analysis and experiment proposal sections below. The platform has substantial research infrastructure, but first-experiment trust depends on resolving/accepting specific limitations (hypothesis-experiment coupling, legacy dataset identity ambiguity, runtime data/provenance verification unavailable in this audit, and governance-authorized execution boundaries).

## 7. Findings and blockers

### Critical blockers

| Finding | Evidence | Why it matters | Smallest reasonable remediation | Authorization/data-access/research-semantics impact | Tests needed |
| --- | --- | --- | --- | --- | --- |
| No authorized validation/OOS execution path | `AuthorizationGate` deny-by-default; no production provider; validation routes do not supply provider; Stage 3I/3J records | A first experiment can be prepared/designed, but no OOS/validation claim can be executed or trusted as authorized. | None inside code before governance decision; maintain deny-by-default and require explicit external authorization record/process. | Changes authorization semantics only if implemented incorrectly; correct remediation requires governance authorization, not code bypass. | Existing `test_validation_authorization.py`, `test_validation_service.py`, API tests; any provider work needs explicit governance tests. |
| Runtime dataset/provenance state not verified in this audit | `alembic current` failed with no local PostgreSQL; no DB inspection performed | Readiness for an actual run depends on real stored candles, manifests, and run records being present and verifiable. | Before any authorized run, verify DB connectivity, migration state, dataset availability, and manifest verification on the target environment using read-only checks. | No authorization change; may require approved access to non-restricted development data already within authorized range. | Environment smoke checks: migration current, dataset fingerprint verification, manifest/report verification on selected run IDs. |
| Experiment definition does not carry hypothesis identity | `ExperimentSubmission`/`configuration_of` in `services/experiment/service.py` exclude replay/client key only; no `hypothesis_id` | A run can be executed without binding intent at creation time, weakening pre-registration discipline and enabling post-hoc narrative. | Minimal additive optional field (e.g., `hypothesis_id`, `hypothesis_version`) recorded in config/fingerprint/display, without changing existing records. | Changes research semantics mildly (stronger provenance); no authorization/data access change. Backward compatibility needed for old experiments. | Schema/API/repository/orchestration tests; migration not required if stored in config JSON; frontend display test. |

### Important limitations

| Finding | Evidence | Why it matters | Smallest reasonable remediation | Impact | Tests needed |
| --- | --- | --- | --- | --- | --- |
| Dual dataset identity representations | `runner.dataset_fingerprint` returns 16-char legacy hash; Stage 3H `DatasetIdentity.fingerprint` is 64-hex; manifests store Stage 3H identity | Consumers can confuse identifiers, weakening reproducibility claims. | Document and expose canonical field names clearly; deprecate legacy field in UI/API docs or label as legacy content hash. Avoid destructive migration. | Documentation/semantics clarity; no data-access change. | Unit tests for manifest/report fields; API schema tests. |
| Hypothesis workflow is not enforced by UI/API | Hypotheses can be linked after experiments; no required pre-registration gate | First experiment may proceed without falsifiable pre-commitment. | Procedural control: require approved hypothesis record before execution request; optionally add UI warning/banner. | Research process discipline; no code-enforced authorization change unless requested. | Process checklist; optional UI test for warning. |
| No real-data smoke run was performed | Stage constraint; audit only | Cannot confirm environment/runtime performance, data completeness, or end-to-end execution on current machine. | Run a separately authorized, minimal, non-OOS development-range smoke backtest after approval. | Requires explicit authorization and data access within approved development range. | Smoke test with bounded candle count; verify manifest/report/reconciliation artifacts. |
| Statistical/selection-bias controls are descriptive | `bias.py`, evaluation evidence modules | Multiple testing and researcher degrees of freedom remain possible. | Pre-register hypothesis/criteria; limit variant count; record rejected variants. | Process discipline; no new statistical method. | Hypothesis assessment tests already cover diagnostics; process audit only. |

### Improvements

| Finding | Evidence | Why it matters | Smallest reasonable remediation | Impact | Tests needed |
| --- | --- | --- | --- | --- | --- |
| Frontend lacks explicit "not authorized / not executed" banners on all research actions | UI pages exist but audit was static | Users may overinterpret available controls. | Add clear banners for validation/OOS/experiment execution constraints where relevant. | UX clarity only. | Frontend rendering tests. |
| Compare/hypothesis views depend on existing report metric paths | `assessment.py`, compare helpers | Missing metrics become not-evaluable; good, but can surprise users. | Improve UI copy for missing metrics and provenance gaps. | UX clarity. | View/helper tests. |

### Future capabilities (out of first-experiment scope)

- Automated strategy discovery, parameter optimization, ML selection/ranking.
- Live/paper trading connectivity.
- Production authorization provider and governance workflow engine.
- Distributed execution/job queue.
- Cross-symbol/portfolio-level research execution beyond current declared capabilities.

## 8. Readiness decision

**READY WITH CONDITIONS**

The platform appears structurally capable of supporting a narrow, controlled, development-range first experiment design, but only under explicit user authorization and after resolving/accepting the critical blockers above. This is **not** authorization to execute any experiment, validation, or OOS run.
