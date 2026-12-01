# Stage 3P — Final Review

**STATUS: READ-ONLY REVIEW — NO EXECUTION — NO AUTHORIZATION**

This document records the final governance and consistency review of the complete experiment proposal. No experiment, backtest, validation, OOS, Gate 2, or Gate 5 operation was performed. No restricted or reserved data was accessed. No application code was modified.

---

## 1. Repository State

| Item | Value |
| --- | --- |
| **Branch** | `main` |
| **HEAD** | `4f8cc5f4844c1dde218ff302f5a3358f3f90d880` |
| **origin/main** | `4f8cc5f4844c1dde218ff302f5a3358f3f90d880` |
| **HEAD == origin/main** | Yes |
| **Worktree** | Clean (no uncommitted changes) |
| **Alembic code head** | `20261201_0011` (verified via `alembic heads`, exit 0) |
| **Runtime DB revision** | Not verifiable — PostgreSQL at `127.0.0.1:5432` connection refused (exit 1) |
| **Stage 3K acceptance** | `docs/STAGE3K_FINAL_ACCEPTANCE.md` — READY WITH CONDITIONS |
| **Stage 3L acceptance** | `docs/STAGE3L_FINAL_ACCEPTANCE.md` — PASS for remediation scope; proposal blocked |
| **Stage 3M acceptance** | `docs/STAGE3M_OWNER_DECISIONS.md`, `docs/STAGE3M_STRATEGY_AND_PARAMETER_COMPATIBILITY.md`, `docs/STAGE3M_RESEARCH_PATH_COMPARISON.md` — all decisions OPEN |
| **Stage 3N acceptance** | `docs/STAGE3N_FINAL_ACCEPTANCE.md` — preflight complete; NOT AUTHORIZED |
| **Stage 3O acceptance** | `docs/STAGE3O_FINAL_ACCEPTANCE.md` — decimal transport implemented; NOT AUTHORIZED |

---

## 2. Documents and Implementation Inspected

### Stage 3K documents
- `docs/STAGE3K_FIRST_EXPERIMENT_PROPOSAL.md` — original BTC/IRT proposal
- `docs/STAGE3K_FINAL_ACCEPTANCE.md` — READY WITH CONDITIONS

### Stage 3L documents
- `docs/STAGE3L_FEASIBILITY_AND_COMPATIBILITY.md` — feasibility matrix
- `docs/STAGE3L_PRE_EXPERIMENT_CHECKLIST.md` — 15 owner-facing items
- `docs/STAGE3L_FINAL_ACCEPTANCE.md` — PASS for remediation scope

### Stage 3M documents
- `docs/STAGE3M_RESEARCH_PATH_COMPARISON.md` — Path A (BTCUSDT) vs Path B (BTC/IRT)
- `docs/STAGE3M_STRATEGY_AND_PARAMETER_COMPATIBILITY.md` — decimal transport design
- `docs/STAGE3M_OWNER_DECISIONS.md` — 8 required owner decisions, all OPEN

### Stage 3N documents
- `docs/STAGE3N_AUTHORIZED_DATA_INTERVAL.md` — authorized boundaries and selected interval
- `docs/STAGE3N_EXPERIMENT_PREFLIGHT.md` — exact hypothesis version, strategy identity, experiment config
- `docs/STAGE3N_OWNER_AUTHORIZATION_REQUEST.md` — authorization request with known risks
- `docs/STAGE3N_FINAL_ACCEPTANCE.md` — preflight acceptance

### Stage 3O documents
- `docs/STAGE3O_DECIMAL_TRANSPORT.md` — canonical grammar, compatibility, test evidence
- `docs/STAGE3O_REGISTRATION_READINESS.md` — hypothesis binding, config compatibility, registration-only workflow
- `docs/STAGE3O_RUNTIME_DATABASE_READINESS.md` — PostgreSQL config, verification status
- `docs/STAGE3O_FINAL_ACCEPTANCE.md` — complete acceptance report

### Implementation inspected
- `backend/app/schemas/experiment.py` — `ExperimentSubmission` schema, `validate_decimal_parameters` model validator
- `backend/app/services/backtest/registry.py` — `StrategyDefinition`, `decimal_parameters` field
- `backend/app/services/backtest/baselines.py` — `donchian_breakout` registration with decimal params
- `backend/app/services/backtest/decimal_canonical.py` — canonical decimal string module
- `backend/app/services/strategy/adapter.py` — `prepare_strategy()` with Decimal conversion
- `backend/app/services/experiment/service.py` — orchestration service, hypothesis binding resolution
- `backend/app/services/backtest/runner.py` — backtest runner, manifest generation
- `backend/app/services/provenance/dataset.py` — dataset fingerprinting
- `backend/app/api/routes/experiment.py` — experiment API routes
- `backend/app/api/routes/backtest.py` — backtest API routes
- `backend/app/services/evaluation/config.py` — evaluation config, `allowed_modes`
- `backend/app/services/evaluation/provenance.py` — run verification, deny-by-default
- `backend/app/core/config.py` — application configuration
- `backend/alembic/versions/` — migration definitions (head: `20261201_0011`)
- `backend/data/datasets/manifest.json` — dataset manifest (1h SHA-256)

---

## 3. Cross-Stage Discrepancy Table

| Item | Stage/document value | Implementation value | Finding | Required action |
| --- | --- | --- | --- | --- |
| Hypothesis ID | "Not yet bound" (Stage 3N, 3O) | No hypothesis record exists in DB; binding columns are nullable and unpopulated | Consistent: binding not applied | Owner must create hypothesis record and apply Stage 3L binding before experiment creation |
| Hypothesis version | "Not yet bound" (Stage 3N, 3O) | No immutable version exists | Consistent: no version to bind | Same as above |
| Instrument | BTC/IRT (Stage 3K original); BTCUSDT (Stage 3N onward) | BTCUSDT defaults in `ExperimentSubmission` and `config.py`; no IRT provider path exists | **Discrepancy**: Original proposal specified BTC/IRT; Stage 3N switched to BTCUSDT via Path A. Owner has not explicitly approved this substitution | Owner must explicitly approve or reject BTCUSDT as the market |
| Decimal parameter transport | Proposed canonical strings (Stage 3M); implemented (Stage 3O) | `decimal_canonical.py` module added; `registry.py` has `decimal_parameters`; `adapter.py` converts at boundary; `ExperimentSubmission` validates at API boundary | **Resolved by Stage 3O**: Previously documented as blocker; now implemented and tested | No further action required for transport; owner must approve the design |
| Date boundaries | `[2021-01-01, 2024-01-01)` (Stage 3K, 3N); authorized dev range `[2021-01-01, 2024-07-01)` (all stages) | `ExperimentSubmission` accepts any `start`/`end` with no range enforcement | **Discrepancy**: Code does not enforce authorized development interval; range enforcement is governance-only | Owner must confirm interval; code-level enforcement is a separate concern |
| Dataset fingerprint | SHA-256 `52e9ce9b...` (Stage 3N, 3O) | Manifest file contains same fingerprint; full-file scan not performed | Consistent: fingerprint from manifest metadata | Full-candle-file scan still blocked by reserved-data constraint |
| Strategy source SHA-256 | `263be88a...` (Stage 3N, 3O) | Current HEAD `baselines.py` sha256 is `6374b66e...`; changed by Stage 3O adding `decimal_parameters` registration | **Discrepancy**: recorded hash is stale relative to HEAD; run-time `strategy_identity()` will record the current hash | Authorization package must cite current hash and note drift; owner should re-review the exact source at approval time |
| Registration vs. execution | Stage 3O claimed `POST /api/v1/experiments` creates an immutable DRAFT definition without execution | `submit()` loads candles and calls `run_backtest(...)` in the same request (docstring: "Validate, execute and evaluate"); no registration-only endpoint exists | **Critical discrepancy**: registering executes a backtest; there is no freeze-only path | Owner cannot approve "registration only" today; that requires a separate implementation (do not build in Stage 3P) |
| Strategy version | `"1"` (Stage 3L, 3N, 3O) | Registry declares no `StrategyCapabilities`; fallback to `"1"` | Consistent: documented as fallback | Owner should treat `"1"` as current identity, not validation |
| Decimal representation | Canonical strings `"0.02"`, `"2"`, `"0.01"` (Stage 3M, 3N, 3O) | `ExperimentSubmission` validates canonical strings at API boundary; `prepare_strategy()` converts to `Decimal` | **Resolved by Stage 3O**: Previously documented as blocker | No further action required |
| Accounting currency | USDT (Stage 3N, 3O) | `ExperimentSubmission` default `accounting_currency = "USDT"` | Consistent | Owner must approve if IRT is required |
| Initial capital | `100,000,000` (Stage 3N, 3O) | `ExperimentSubmission` default `initial_capital = Decimal("100000000")` | Consistent | Owner must approve exact value |
| Fee rate | `0.001` (Stage 3N, 3O) | `ExperimentSubmission` default `fee_rate = Decimal("0.001")` | Consistent | Owner must approve; not measured |
| Spread rate | `0.0002` (Stage 3N, 3O) | `ExperimentSubmission` default `spread_rate = Decimal("0.0002")` | Consistent | Owner must approve; not measured |
| Slippage rate | `0.0001` (Stage 3N, 3O) | `ExperimentSubmission` default `slippage_rate = Decimal("0.0001")` | Consistent | Owner must approve; not measured |
| Cost scale | `1` (Stage 3N, 3O) | `ExperimentSubmission` default `cost_scale = Decimal("1")` | Consistent | No action required |
| Warm-up | `lookback + 1` >= 21 bars (all stages) | Strategy returns `HOLD` until `len(history) >= lookback + 1` | Consistent: implemented in strategy code | No automatic warm-up exclusion in simple dev backtest path; owner must approve handling |
| Minimum trade count | >= 30 proposed floor (Stage 3K, 3N) | No code-level enforcement; no sufficiency threshold approved | Consistent: documented as proposed, not approved | Owner must approve or modify |
| Configuration fingerprint | Not yet computed (Stage 3N) | `fingerprint()` hashes sorted JSON; canonical strings now make it deterministic | **Partially resolved by Stage 3O**: Fingerprint can now be computed with canonical strings | Compute after owner approves configuration |
| Hypothesis binding | Not applied (Stage 3N, 3O) | Stage 3L columns exist; no binding invoked | Consistent: columns exist but unpopulated | Owner must create hypothesis record and bind before execution |
| Runtime DB status | Unavailable (all stages) | Connection refused at `127.0.0.1:5432` | Consistent: documented blocker | Owner must provide PostgreSQL instance |
| Alembic code head | `20261201_0011` (Stage 3K, 3L, 3N) | `alembic heads` returns `20261201_0011` | Consistent | No action required |
| Authorization gates | Deny-by-default (all stages) | `EvaluationConfig.allowed_modes = ("research",)`; `verify_run()` rejects non-research modes | Consistent: no bypass introduced | No action required |

### Key discrepancies requiring owner decision

1. **Instrument substitution**: BTCUSDT vs. original BTC/IRT — owner must explicitly approve or reject.
2. **Date boundary enforcement**: Code accepts any interval; range enforcement is governance-only. Owner must decide whether code-level enforcement is needed.
3. **Decimal transport design**: Implemented in Stage 3O; owner must approve the canonical-string approach.
4. **Cost assumptions**: All unmeasured; owner must approve exact values.
5. **Warm-up handling**: No automatic exclusion; owner must approve approach.

---

## 4. Authorization Review Findings

### Validation/OOS deny-by-default

- **Status: CONFIRMED** — `EvaluationConfig.allowed_modes` defaults to `("research",)` in `backend/app/services/evaluation/config.py`. `verify_run()` rejects unknown or non-research modes with the explicit message that reserved or holdout data needs separate authorization.
- **No production authorization provider** has been introduced without approval. Routes use only a DB session dependency; no user/role authorization layer was found in the inspected experiment/backtest/verification routes.
- **Experiment registration is NOT equivalent to execution authorization — but there is no registration-only path.** `POST /api/v1/experiments` calls `submit()`, which loads candles and calls `run_backtest(...)` in the same request (docstring: "Validate, execute and evaluate"). Submitting a definition therefore **executes a backtest**; there is no endpoint that freezes a definition without executing. This contradicts the Stage 3O registration-readiness claim and is the most material finding of Stage 3P. It does not create an *un*authorized bypass — a submission still requires the caller to invoke it — but it means "approve registration only" is not an approvable operation in the current code.
- **No new execution bypass** exists. The `RunMode.RESEARCH` mode is hard-coded in orchestration; no path to validation/OOS execution exists in the codebase.
- **Hypothesis status does not automatically grant approval.** Stage 3L binding is traceability only: it does not approve, authorize, change status, create hypothesis links, or create an execution path.
- **The owner-facing approval request cannot be interpreted as a completed authorization.** All Stage 3 documents are explicitly labeled "NOT AUTHORIZED — NOT EXECUTED."

### Hypothesis binding (Stage 3L)

- Optional `hypothesis_id` and `hypothesis_version` are accepted at submission; both or neither are required.
- The service resolves and stores `hypothesis_definition_fingerprint` from the exact immutable version.
- Invalid, missing, mismatched, or fingerprint-inconsistent references are rejected at the `hypothesis` stage before candle access or execution.
- Binding is copied into the frozen configuration and dedicated nullable columns.
- Lifecycle transitions do not rewrite the binding.
- The run manifest records `market.hypothesis` with the same triple.
- Hypothesis lifecycle status is deliberately ignored. Binding does not approve, authorize, change status, or create an execution path.

### Decimal transport (Stage 3O)

- Canonical decimal string grammar: `^-?(0|[1-9][0-9]*)(\.[0-9]+)?$`
- Enforced at API boundary via `ExperimentSubmission.validate_decimal_parameters`
- Conversion to `Decimal` at strategy construction boundary via `prepare_strategy()`
- Historical rows with numeric values remain untouched and readable
- No backfill or reinterpretation of legacy data
- 25 unit tests pass; backward compatibility verified

---

## 5. Operational Prerequisites

### Mandatory for registration (before `POST /api/v1/experiments`)

> **Note:** In the current codebase, `POST /api/v1/experiments` both registers (freezes) and executes a backtest in one request; there is no registration-only step. The "registration" column below therefore describes the preconditions that are checked before `submit()` proceeds to execute, not a separately approvable operation.

1. **Immutable hypothesis record must exist** — no hypothesis has been created; binding requires it.
2. **Stage 3L binding must be applied** — `hypothesis_id` and `hypothesis_version` must be populated.
3. **Decimal transport design must be approved** by owner — implemented in Stage 3O but approval pending.
4. **Experiment definition must be frozen** with exact parameters, costs, interval, and strategy.

### Mandatory for execution (before backtest run)

5. **Development PostgreSQL must be available** at `127.0.0.1:5432` (or configured host) — currently unavailable.
6. **Runtime dataset presence must be verified** — selected interval `[2021-01-01T00:00:00Z, 2024-01-01T00:00:00Z)` within authorized development range.
7. **Provenance verification must succeed** — dataset fingerprint, strategy identity, and run manifest must be consistent.
8. **Explicit execution authorization** — separate from registration authorization.

### Mandatory for persistence (run records, manifests, evaluation reports)

9. **PostgreSQL must be running** — `ExperimentRecord`, `BacktestRun`, and related tables require database connectivity.
10. **Alembic migration must be at head** — `20261201_0011` must be applied to the runtime database.
11. **No production database connection** — only development/test databases permitted.

### Distinguishing these requirements

| Requirement | Registration | Execution | Persistence |
| --- | --- | --- | --- |
| PostgreSQL available | Not strictly required (schema validation only) | Required (run records) | Required (all persistence) |
| Hypothesis record | Required (binding) | Required (traceability) | Required (manifest) |
| Dataset verified | Not required | Required (provenance) | Required (manifest) |
| Decimal transport | Required (validation) | Required (arithmetic) | Required (fingerprint) |
| Execution authorization | Not required | Required (separate) | Not required |
| Registration authorization | Required | Not required (execution is separate) | Not required |

---

## 6. Remaining Blockers

| # | Blocker | Severity | Owner action required |
| --- | --- | --- | --- |
| 1 | No immutable hypothesis record exists | Critical | Create hypothesis record and apply Stage 3L binding |
| 2 | Decimal transport design not approved | Critical | Approve canonical-string design (implemented in Stage 3O) |
| 3 | PostgreSQL unavailable at `127.0.0.1:5432` | Critical | Provide development PostgreSQL instance |
| 4 | BTCUSDT not explicitly approved as market substitution | Critical | Approve or reject BTCUSDT vs. BTC/IRT |
| 5 | Cost assumptions unmeasured | Major | Approve exact fee/spread/slippage/latency values |
| 6 | Warm-up handling not approved | Major | Approve explicit warm-up exclusion or current behavior |
| 7 | Minimum trade count not approved | Major | Approve >= 30 or modify |
| 8 | Development interval not explicitly approved | Major | Approve `[2021-01-01, 2024-01-01)` or modify |
| 9 | Gap locations unverified within selected interval | Minor | Requires bounded data read path (owner-approved) |
| 10 | Source provenance incomplete (extraction date missing) | Minor | Record in manifest or accept as limitation |
| 11 | Strategy version is fallback `"1"` | Minor | Document as current identity, not validation |
| 12 | No code-level interval enforcement | Minor | Owner decides if needed |
| 13 | No registration-only path; `POST /api/v1/experiments` executes a backtest | Critical (if separate registration approval is desired) | Owner either authorizes execution directly, or requests a separate freeze-only registration path as a code change |

---

## 7. Final Recommendation

**READY WITH CONDITIONS**

The proposed configuration is internally consistent and technically supported in its design, but specific conditions must be resolved before execution. The owner can review the proposal and make an informed authorization decision, but the following must be resolved before any execution:

1. Create an immutable hypothesis record and apply Stage 3L binding.
2. Approve the decimal transport design (implemented in Stage 3O).
3. Provide a development PostgreSQL instance.
4. Explicitly approve or reject BTCUSDT as the market.
5. Approve cost assumptions, warm-up handling, minimum trade count, and development interval.
6. Decide whether direct execution approval is acceptable, or whether a separate freeze-only registration path must be implemented first (none exists today).

The correction of the Stage 3O "registration-only" claim (see Sections 3–4) is the only substantive change Stage 3P makes relative to prior summaries; it does not alter code, configuration, or governance.

The platform structurally supports the proposed experiment design. The remaining blockers are operational (database availability, hypothesis creation) and governance (owner approvals), not technical defects. No critical defect or inconsistency prevents a responsible authorization request.

This decision is **NOT authorization**. The owner must explicitly choose one of the three options in the authorization package's decision section.

---

## 8. Explicit Confirmation: No Research Execution or Restricted-Data Access Occurred

**Confirmed:** The following did NOT occur during Stage 3P:

- [x] No backtest or experiment was executed
- [x] No temporal validation, walk-forward, OOS, Gate 2, or Gate 5 operation was executed
- [x] No restricted or reserved data was accessed, decoded, inspected, or consumed
- [x] No paper trading, live trading, or exchange order execution was enabled
- [x] No optimization, parameter search, automated discovery, or ML-based selection was performed
- [x] No strategy parameters were modified to improve apparent results
- [x] No historical research records were modified
- [x] No claims of profitability, edge, robustness, or validation were made
- [x] No experiment run record was created
- [x] No evaluation report was generated from real market data
- [x] No authorization gates or governance requirements were changed
- [x] No database was started, migrated, seeded, or queried
- [x] No application code was modified
- [x] Only two new documentation files were added

**All Stage 3P work was performed as read-only review and documentation.** No execution infrastructure was engaged. The Stage 3P review is complete and ready for owner decision.

---

## 9. Checks Performed

| Check | Result | Exit code |
| --- | --- | --- |
| `git branch --show-current` | `main` | 0 |
| `git rev-parse HEAD` | `4f8cc5f4844c1dde218ff302f5a3358f3f90d880` | 0 |
| `git rev-parse origin/main` | `4f8cc5f4844c1dde218ff302f5a3358f3f90d880` | 0 |
| `git status --short` | clean | 0 |
| `cd backend && alembic heads` | `20261201_0011 (head)` | 0 |
| `cd backend && alembic current` | connection refused at `127.0.0.1:5432` | 1 |
| Document inspection | All Stage 3K–3O documents read and cross-referenced | N/A |
| Code inspection | All relevant implementation files inspected | N/A |
| Cross-stage consistency check | Discrepancy table produced (see Section 3) | N/A |
| Authorization boundary review | All boundaries confirmed intact (see Section 4) | N/A |

---

**FINAL DECISION: READY WITH CONDITIONS**

*This decision is not authorization. The owner must explicitly choose one of the three options in the authorization package's decision section.*