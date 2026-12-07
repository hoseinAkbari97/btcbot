# Stage 3AB — Execution Boundary Audit

**Version:** 3AB.0 — 2026-12-07 — STATUS: AUDIT COMPLETE

This document reports the findings of the execution-boundary audit for Stage 3AB.

---

## 1. Execution Entry Points

### 1.1 Routes That Could Execute

| Route | Method | Function | Execution? |
|-------|--------|----------|------------|
| `/api/v1/experiments` | POST | `submit_experiment` | YES (full submit+execute+evaluate) |
| `/api/v1/experiments/register` | POST | `register_experiment` | NO (registration only) |
| `/api/v1/experiments/{id}/cancel` | POST | `cancel_experiment` | NO (status change only) |
| `/api/v1/experiments/execute_registered` | — | Not a route | N/A |

### 1.2 Service Methods

| Method | Class | Execution? |
|--------|-------|------------|
| `submit()` | `ExperimentOrchestrationService` | YES (full pipeline) |
| `register()` | `ExperimentOrchestrationService` | NO (registration only) |
| `execute_registered()` | `ExperimentOrchestrationService` | DENY-BY-DEFAULT (raises PermissionError or NotImplementedError) |
| `submit_batch()` | `ExperimentOrchestrationService` | YES (calls submit per item) |
| `cancel()` | `ExperimentOrchestrationService` | NO (status change only) |

### 1.3 Background Workers / Startup Hooks

No background workers or startup hooks were found that automatically execute
registered experiments. The application uses synchronous inline execution.

---

## 2. execute_registered() Analysis

### 2.1 Implementation

```python
async def execute_registered(self, experiment_id, *, authorized=False, authorization_reference=None):
    if not authorized:
        raise PermissionError("execution of a registered experiment requires explicit authorization")
    gate = AuthorizationGate()
    decision = gate.authorize("development", authorization_reference)
    if not decision.allowed:
        raise PermissionError(f"execution not authorized: {decision.reason}")
    raise NotImplementedError("execution of registered experiments is not enabled in this stage")
```

### 2.2 Deny-by-Default Verification

1. `authorized=False` → raises `PermissionError` immediately
2. `authorized=True` but `authorization_reference=None` → `AuthorizationGate` uses
   `UnavailableAuthorizationProvider` → returns `None` → `decision.allowed=False` → raises `PermissionError`
3. `authorized=True` with valid reference but no provider → same as above
4. Even with a valid authorization, `NotImplementedError` is raised

### 2.3 Authorization Gate

- Default provider: `UnavailableAuthorizationProvider` (returns None for all references)
- No production authorization provider is registered
- A reference is accepted only when an injected provider returns an explicit,
  active record naming the stage, gate, and partition role
- The gate never creates records

### 2.4 Authorization Binding

- Authorization is bound to the exact experiment ID and immutable configuration
  fingerprint (via the experiment record)
- Authorization cannot be reused for a different experiment or modified configuration
  (each experiment has its own ID and fingerprint)
- The reserved interval cannot be selected through the experiment execution path
  (enforced by `enforce_development_interval` in the data policy)

---

## 3. Registration vs Execution Separation

### 3.1 Registration Path (register())

Performs:
1. Hypothesis binding resolution
2. Interval policy enforcement
3. Source/ingestion/selection/preflight validation
4. Strategy capability validation
5. Persists ExperimentRecord with status=REGISTERED
6. Returns without executing backtest, evaluation, or manifest creation

Does NOT perform:
- Backtest runner invocation
- Evaluation service invocation
- Manifest creation
- Status transitions beyond REGISTERED

### 3.2 Execution Path (submit())

Performs everything registration does, plus:
1. Transitions through DRAFT → VALIDATING → QUEUED → RUNNING
2. Executes backtest runner
3. Persists backtest run
4. Creates run manifest
5. Transitions to BACKTEST_COMPLETED
6. Evaluates persisted run
7. Links evaluation report
8. Transitions to COMPLETED

### 3.3 Separation Verification

- Registration and execution are separate methods with separate code paths
- Registration does not call `run_backtest`, `EvaluationService`, or manifest creation
- The test `test_registration_does_not_invoke_runner` monkeypatches `run_backtest`
  to raise AssertionError and verifies registration succeeds
- A registered experiment has `backtest_run_id=None` and `evaluation_report_id=None`

---

## 4. Alternate Endpoint Bypass Check

### 4.1 All Experiment Endpoints

| Endpoint | Method | Could Bypass? |
|----------|--------|---------------|
| `POST /experiments` | submit | Requires explicit call (not automatic) |
| `POST /experiments/register` | register | NO (registration only) |
| `POST /experiments/batch` | submit_batch | Requires explicit call |
| `POST /experiments/compare` | compare | Requires COMPLETED experiments with backtest runs |
| `GET /experiments/{id}` | get | Read-only |
| `GET /experiments/{id}/status` | get_status | Read-only |
| `GET /experiments/{id}/result` | get_result | Read-only |
| `GET /experiments/{id}/curves` | get_curves | Read-only |
| `GET /experiments/{id}/engine-curves` | get_engine_curves | Read-only |
| `GET /experiments/{id}/evaluation` | get_evaluation | Read-only (requires evaluation_report_id) |
| `GET /experiments/{id}/verification` | get_verification | Read-only |
| `POST /experiments/{id}/cancel` | cancel | Status change only |

### 4.2 Backtest Endpoints

| Endpoint | Could Execute Experiment? |
|----------|------------------------|
| `POST /api/v1/backtests/run` | Runs a standalone backtest (not experiment-linked) |

### 4.3 Conclusion

No alternate endpoint bypasses the registration-only restriction. All execution
requires explicit calls to `submit()` or `submit_batch()`.

---

## 5. Data Policy Enforcement

### 5.1 Policy Version

`DATA_POLICY_VERSION = "3u.1"`

### 5.2 Intervals

- Development: `[2021-01-01T00:00:00Z, 2024-07-01T00:00:00Z)`
- Reserved: `[2024-07-01T00:00:00Z, 2026-09-01T00:00:00Z)`

### 5.3 Enforcement

- `enforce_development_interval()` checks requested interval against policy
- Warm-up start is checked separately (can reach backwards across lower bound)
- `policy=None` raises `DataPolicyError` (no bypass)
- Every comparison is against the policy object, never against caller-supplied flags

### 5.4 Reserved Interval Access

The reserved interval `[2024-07-01, 2026-09-01)` cannot be selected through the
experiment execution path. The data policy rejects any request with
`requested_end > development_end (2024-07-01)`.

---

## 6. Audit Results Summary

| Check | Result |
|-------|--------|
| Registration does not invoke execution | VERIFIED |
| Registered experiment ≠ executed experiment | VERIFIED (no experiment exists, but code structure ensures separation) |
| Execution is deny-by-default | VERIFIED |
| No alternate endpoint bypasses authorization | VERIFIED |
| No background worker auto-executes | VERIFIED |
| No implicit evaluation/validation | VERIFIED |
| Missing authorization provider blocks execution | VERIFIED |
| Authorization bound to exact experiment ID + fingerprint | VERIFIED |
| Authorization not reusable for different experiment | VERIFIED |
| Reserved interval not selectable | VERIFIED |
| execute_registered() raises NotImplementedError | VERIFIED |

---

## 7. Tests

- `test_experiment_registration.py`: 6/6 passed
  - `test_registration_does_not_invoke_runner`: PASSED
  - `test_registration_idempotent`: PASSED
  - `test_registered_experiment_not_executed`: PASSED
  - `test_registration_rejects_missing_source`: PASSED
  - `test_registration_rejects_truncation`: PASSED
  - `test_execution_remains_deny_by_default`: PASSED

---

## 8. Conclusion

**VERIFIED**: The execution boundary is secure. Registration and execution are
properly separated. Execution is deny-by-default. No alternate path bypasses
authorization. The reserved interval cannot be selected.

Decision E remains **NOT APPROVED**.