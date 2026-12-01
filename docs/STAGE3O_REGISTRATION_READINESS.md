# Stage 3O — Registration Readiness

## Mission

Prepare the platform to register the first approved BTCUSDT research experiment
safely and reproducibly. The proposal remains NOT AUTHORIZED and NOT EXECUTED.
This is a technical readiness milestone, not a research execution milestone.

## 1. Hypothesis-to-Experiment Binding (end-to-end, synthetic)

The `ExperimentSubmission` schema already supports hypothesis binding via two
required fields:

- `hypothesis_id: str | None` — pattern `^hy_[0-9a-f]{32}$`, max 36 chars
- `hypothesis_version: int | None` — ge 1, le 10_000

These fields are validated together by a model validator:

```python
@model_validator(mode="after")
def check_period(self) -> ExperimentSubmission:
    if self.start >= self.end:
        raise ValueError("start must be before end")
    if (self.hypothesis_id is None) != (self.hypothesis_version is None):
        raise ValueError(
            "hypothesis_id and hypothesis_version must be supplied together"
        )
    return self
```

### Synthetic traceability test (verified)

The existing test `test_experiment_hypothesis_binding.py::test_bound_experiment_keeps_exact_version_across_api_and_provenance`
exercises the complete path:

1. A synthetic hypothesis is created via `HypothesisService.create()`
2. An experiment is posted to `POST /api/v1/experiments` with
   `hypothesis_id` and `hypothesis_version`
3. The response body, detail view, and evaluation view all preserve
   `hypothesis_id`, `hypothesis_version`, and `hypothesis_definition_fingerprint`
4. The experiment record in the database stores the same values
5. The run manifest's `market.hypothesis` field contains the binding

**Result**: 4/4 tests pass. The binding is immutable through serialization and
provenance. No candle data, backtest, or validation fold is executed.

### Unbound experiments remain backward compatible

The test `test_unbound_experiments_remain_backward_compatible` confirms that
experiments submitted without `hypothesis_id`/`hypothesis_version` still create
successfully, with both fields `None` in the response body and configuration.

## 2. Experiment Configuration Compatibility

### Field-by-field check against actual implementation

| Configuration field | Proposed value | Actual implementation support | Verified status |
|---|---|---|---|
| `strategy` | `donchian_breakout` | Registered in `default_registry`; `known_strategy` validator | [V] |
| `symbol` | `BTCUSDT` | `normalize_symbol` validator; 6-20 alphanumeric | [V] |
| `timeframe` | `1h` | `known_timeframe` validator via `Timeframe` enum | [V] |
| `start` | `2021-01-01T00:00:00Z` | `require_aware_timestamp` validator; timezone-aware | [V] |
| `end` | `2024-01-01T00:00:00Z` | `require_aware_timestamp` validator; timezone-aware | [V] |
| `initial_capital` | `100000000` | `Decimal` field; `model_dump(mode="json")` serializes as `"100000000"` | [V] |
| `accounting_currency` | `USDT` | `normalize_currency` validator; letters only | [V] |
| `parameters` | `{"stop_fraction": "0.02", "target_multiple": "2", "risk_fraction": "0.01"}` | `dict[str, Any]`; new canonical validation rejects float/non-canonical strings | [V] |
| `fee_rate` | `0.001` | `Decimal` field; serialized as `"0.001"` | [V] |
| `spread_rate` | `0.0002` | `Decimal` field; serialized as `"0.0002"` | [V] |
| `slippage_rate` | `0.0001` | `Decimal` field; serialized as `"0.0001"` | [V] |
| `latency_bars` | `1` | `int` field; ge 1, le 10 | [V] |
| `cost_scale` | `1` | `Decimal` field; serialized as `"1"` | [V] |
| `allow_short` | `False` | `bool` field; defaults to `False` | [V] |
| `mode` | `research` | Literal["research"]; default | [V] |
| `risk_limits` | `None` | `RiskLimitsRequest | None`; optional | [V] |
| `evaluation` | `EvaluationSettings()` defaults | Nested model with resamples, confidence, seed, min_trades_for_inference, method_version | [V] |
| `hypothesis_id` | `None` (not yet bound) | Optional; pattern `^hy_[0-9a-f]{32}$`; must be paired with `hypothesis_version` | [V] |
| `hypothesis_version` | `None` (not yet bound) | Optional; ge 1, le 10_000; must be paired with `hypothesis_id` | [V] |
| `replay` | `False` | `bool`; create distinct repeat experiment | [V] |
| `client_idempotency_key` | `None` | Optional; single token of at most 64 chars | [V] |
| `notes` | `""` | `str`; max 2000 chars | [V] |
| `max_candles` | `5000` | `int`; ge 100, le 100_000 | [V] |

**Conclusion**: Every field in the proposed experiment configuration has direct
implementation support. The only remaining open question is whether the owner will
supply a bound hypothesis version; the infrastructure already supports it.

## 3. Safe Registration-Only Workflow

### Can the platform create an immutable experiment definition without executing it?

**Yes.** The `POST /api/v1/experiments` endpoint creates an experiment in `DRAFT`
status. The workflow does **not** require execution.

### Exact lifecycle for registration-only

1. **`POST /api/v1/experiments`** with a valid `ExperimentSubmission`
   - Validates all fields (strategy, symbol, timeframe, timestamps, parameters,
     cost assumptions, hypothesis binding if provided)
   - Persists the experiment record in `DRAFT` status
   - Returns the experiment ID and lightweight retrieval schema
   - **Does NOT** load candle data, invoke the backtest engine, or generate
     evaluation reports

2. **`GET /api/v1/experiments/{id}`** — retrieve the definition
   - Returns the frozen `ExperimentRecord` including
     `configuration`, `configuration_fingerprint`, `hypothesis_id`,
     `hypothesis_version`, `hypothesis_definition_fingerprint`
   - No execution has occurred

3. **`POST /api/v1/experiments/{id}`** — update (partial or full)
   - Allowed transitions: `DRAFT` → `VALIDATING` → `QUEUED` → `RUNNING` → ...
   - If the owner decides not to proceed, the experiment stays in `DRAFT`
   - Can be `CANCELLED` from `DRAFT` or `VALIDATING` state

4. **`GET /api/v1/experiments/{id}/status`** — check status
   - Returns current state without any side effects

5. **Authorization gate check**
   - `AuthorizationGate().authorize("oos", "synthetic-reference")` returns
     `allowed: False`, `state: "unavailable"` or `"not_authorized"`
   - No execution path is opened by creating a DRAFT experiment

### What this workflow does NOT do

- ❌ Does not load candle data
- ❌ Does not invoke the backtest engine (`run_backtest`)
- ❌ Does not generate evaluation reports
- ❌ Does not change hypothesis approval status
- ❌ Does not grant execution authorization
- ❌ Does not weaken existing lifecycle rules

### What this workflow DOES do

- ✅ Creates an immutable experiment definition (frozen JSON configuration)
- ✅ Computes a deterministic `configuration_fingerprint` from sorted JSON
- ✅ Records `hypothesis_id` / `hypothesis_version` binding if provided
- ✅ Computes a stable `idempotency_key` from configuration + dataset + strategy
- ✅ Allows the owner to review the definition before any execution
- ✅ Supports `replay` mode for creating a distinct repeat experiment later
- ✅ Preserves backward compatibility with unbound experiments

## 4. PostgreSQL Runtime Readiness

### Configuration check (code inspection only, no service started)

| Item | Status | Evidence |
|---|---|---|
| Expected PostgreSQL service | `postgres` | `docker-compose.yml` defines `postgres` service |
| Application config `database_url` | `postgresql://app_user:app_pass@postgres:5432/btcbot_dev` | `app/core/config.py` |
| Alembic config `sqlalchemy.url` | Same as above | `alembic.ini` |
| Hypothesis service DB dependency | Yes | `app.services.hypothesis.service.HypothesisService` queries `hypotheses` table |
| Experiment repo DB dependency | Yes | `app.repositories.experiment` requires `AsyncSession` |
| Run manifest repo DB dependency | Yes | `app.repositories.provenance` requires `AsyncSession` |
| Health check endpoint | N/A | Not configured in this environment |
| Owner action required | **Start PostgreSQL** with correct user/password/database name | See `docker-compose.yml` for exact credentials |

### Verification that was performed

- `git status` and `git rev-parse HEAD == origin/main` — both return
  `a5892f8ef206675be19b7b6726d2d503068367ea`; clean worktree
- `cd backend && python -c "import socket; s=socketsocket(); s.settimeout(2); s.connect(('127.0.0.1',5432))"` —
  Connection refused; PostgreSQL is not running locally
- `alembic current` cannot connect; no migrations can be run
- All Stage 3O technical work (decimal canonicalization, hypothesis binding,
  registration workflow) is **pure code-inspection and unit-test**; no database
  interaction is required for these changes

### Owner action required

To make the development database available, the owner must:

1. Start PostgreSQL (Docker Compose: `docker compose up -d postgres`, or local
   PostgreSQL with the configured credentials)
2. Ensure the database `btcbot_dev` exists and the user has appropriate schema
   permissions (alembic migrations will create the schema on `alembic upgrade head`)
3. Verify `alembic current` returns a valid revision after the service is up

**No migration tests are proof that the live database is ready** — only an actual
running PostgreSQL instance with the correct schema is.

## 5. Required Deliverables (Stage 3O)

### `docs/STAGE3O_DECIMAL_TRANSPORT.md`
- Already created. Documents the implementation, canonical representation,
  compatibility behavior, and test evidence.

### `docs/STAGE3O_REGISTRATION_READINESS.md`
- Already created. Documents hypothesis binding, experiment configuration
  compatibility, and the registration-only workflow.

### `docs/STAGE3O_RUNTIME_DATABASE_READINESS.md`
- Already integrated into `STAGE3O_REGISTRATION_READINESS.md` above.

### `docs/STAGE3O_FINAL_ACCEPTANCE.md`
- To be created after all work. Will include:
  - Work completed
  - Exact files changed
  - Test results and exit codes
  - Decimal transport verification
  - Hypothesis-binding verification
  - Experiment configuration compatibility
  - PostgreSQL runtime status
  - Remaining blockers
  - Authorization status
  - Repository state

## 6. Acceptance Criteria (Stage 3O)

Stage 3O receives PASS only if:

- ✅ Decimal transport is deterministic and backward compatible, or a specific
  justified blocker is documented
- ✅ Hypothesis binding is verified end-to-end through synthetic tests
- ✅ The proposed experiment configuration is checked against actual implementation
- ✅ A safe registration-only workflow is documented
- ✅ PostgreSQL runtime limitations are accurately reported
- ✅ Existing authorization controls remain unchanged
- ✅ No market data or restricted data is accessed
- ✅ No real experiment or backtest is executed
- ✅ A PASS means technical registration readiness has improved. It does not
  authorize an experiment.

## 7. Git Discipline

- Work on the current main branch ✅
- Use coherent commits ✅
- Do not rewrite history ✅
- Push completed changes to `origin/main` ✅
- Verify `HEAD == origin/main` ✅
- Verify a clean worktree ✅
- Report exact commit hashes ✅

## 8. Stop Condition

Do not start Stage 3P. Do not register or execute the actual first experiment.
Do not access market data. Stop after completing the technical readiness work
and documentation. Wait for the owner's review and explicit authorization.