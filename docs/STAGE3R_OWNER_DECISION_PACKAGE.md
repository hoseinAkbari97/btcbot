# Stage 3R — Owner Decision Package

**STATUS: AWAITING OWNER DECISIONS — NOTHING AUTHORIZED — NOTHING EXECUTED**

This document prepares five **separate** owner decisions. It does not approve a
hypothesis, create a hypothesis record, implement registration-only support,
authorize a backtest, start PostgreSQL, or apply a migration. No hypothesis or
experiment record was created. No market data was read, scanned, decoded or
queried. No persistent service was started, stopped or migrated. No strategy
parameter, cost assumption, threshold or authorization gate was changed.

---

## 0. Verification Basis

| Item | Value |
| --- | --- |
| Repository | `/home/hakbari/projects/btcbot` |
| Branch | `main` |
| Review base HEAD | `852692238a218ee1e758eeef662ef05e3e88e817` |
| `origin/main` at review base | identical to HEAD |
| Worktree at review base | clean |
| Alembic code head | `20261201_0011` (single head) |
| Runtime PostgreSQL revision | not verified — no btcbot PostgreSQL instance is running |
| Stage 3Q final acceptance | `READY WITH CONDITIONS` |
| Stage 3R scope | documentation, code inspection, and synthetic-fixture tests only |

Stage 3R treats the Stage 3P and Stage 3Q conclusions as claims and re-checks
them against the current code. The verification record is in
`docs/STAGE3R_FINAL_REVIEW.md`. This package states the decisions; that review
states what was verified and what remains unverified.

---

## 1. Decision Index

| ID | Decision | Current state | Depends on |
| --- | --- | --- | --- |
| **A** | Approve or reject the proposed hypothesis content | proposed only | none |
| **B** | Authorize creation of the immutable hypothesis record | no record exists | A, E |
| **C** | Decide whether registration-only support is required | not implemented | none |
| **D** | Authorize exactly one fixed research backtest | not authorized | A, B, E, and an explicit `max_candles` |
| **E** | Authorize PostgreSQL startup and migration | service not running | none |

> **No combined approval.** Each decision has its own options and its own
> response line. A reply that approves one item does not approve any other item.
> Do not replace the five answers with a single "approved" checkbox.

---

## A. Hypothesis Approval

### A.1 Question

Does the owner approve the research content of the proposed hypothesis,
including its market substitution, falsification rule, and evaluation intent?

### A.2 Proposed content for approval

| Field | Proposed content |
| --- | --- |
| **H1 (proposed)** | For BTCUSDT on `1h` candles, entering long on a breakout above the prior 20-bar Donchian high and exiting by the existing strategy exit rule produces mean net `R` > 0 after configured fee/spread/slippage/latency costs over the proposed development sample, with enough closed trades to be interpretable. |
| **H0 (proposed)** | Mean net `R` <= 0 after costs; observed performance is indistinguishable from no edge or is worse than flat/random controls under identical assumptions. |
| **Primary metric (proposed)** | Mean net `R` per closed trade after all configured costs, from the reconciled trade ledger. |
| **Falsification (proposed)** | Contradicted if mean net `R` <= 0, break-even cost multiplier <= 1.0, trade count is below the approved interpretability floor, reconciliation fails, or provenance fails. Gross PnL alone is not support. |
| **Proposed interpretability floor** | At least 30 closed trades before any descriptive directional reading. This is a proposed design choice, not an approved sufficiency threshold. |
| **Market** | BTCUSDT. The original Stage 3K hypothesis named BTC/IRT. The Stage 3N substitution to BTCUSDT has not been explicitly approved by the owner. |
| **Status** | Proposed only. No hypothesis record exists. No lifecycle transition has been made. |

### A.3 Criteria requirement

The hypothesis schema requires at least one `Criterion` before a record can be
created. The prior documents do not contain an owner-approved criterion set. A
hypothesis approval therefore also needs a decision on the criterion or criteria
to freeze. Stage 3R does not invent a threshold; the proposed `>= 30` trade
interpretability floor and `mean net R > 0` reading remain proposals until the
owner approves or replaces them.

### A.4 Options

- **A1 — Approve as proposed.** Approve H1, H0, the BTCUSDT substitution, the
  primary metric, the falsification rule, and the proposed criterion basis
  described above.
- **A2 — Approve with changes.** Approve the research direction but specify
  changes to the statement, null hypothesis, market, metric, thresholds, or
  criteria. Changes require a new reviewed hypothesis version before record
  creation.
- **A3 — Reject.** Do not approve the hypothesis. Decisions B and D do not
  become applicable.

### A.5 Effect and limits

Approval under A is **research-content approval only**. It does not create a
hypothesis record, start PostgreSQL, run a migration, register an experiment,
execute a backtest, or authorize validation/OOS access.

**A response:** `A: [ ] A1   [ ] A2 (changes: ______)   [ ] A3`

---

## B. Hypothesis Record Creation

### B.1 Question

Does the owner authorize creating the immutable hypothesis record for the
content approved under A, without creating an experiment or running a backtest?

### B.2 Exact operation

| Item | Value |
| --- | --- |
| Endpoint | `POST /api/v1/hypotheses` |
| Payload | The approved A content, including at least one criterion |
| Result | One stable `hypothesis_id` of the form `hy_<fingerprint[:32]>`, version `1`, and a definition fingerprint |
| Immutability | Version 1 is frozen; later changes append a new version through `POST /api/v1/hypotheses/{id}/versions` |
| Execution effect | None. This endpoint does not load candles, register an experiment, or call the backtest runner |
| Database requirement | PostgreSQL running and migrated to head `20261201_0011` (decision E) |
| Duplicate design | An identical design fingerprint resolves to the same hypothesis ID; a conflicting duplicate is rejected rather than silently duplicated |

The record is a research artifact. Its existence is not an execution
authorization, not a profitability claim, and not a lifecycle approval. The
service deliberately ignores hypothesis lifecycle status when an experiment is
later bound to the exact version.

### B.3 Preconditions

- Decision A is resolved with approved hypothesis text, market, criteria, and
  evaluation intent.
- Decision E has made PostgreSQL available and current, or the owner accepts
  that this decision remains blocked until it is.
- The exact record payload is frozen before submission; no field is edited
  after creation.

### B.4 Options

- **B1 — Authorize creation now.** Create exactly one hypothesis record using
  the A-approved payload. Record the returned ID, version, and fingerprint in
  the decision log. Do not create an experiment.
- **B2 — Defer creation.** Keep B blocked until A changes, the criterion set is
  settled, or PostgreSQL is ready.
- **B3 — Do not create a record.** No hypothesis record is written. Decision D
  remains inapplicable because the proposed experiment would be unbound.

### B.5 Effect and limits

B authorizes a database write to the hypothesis tables only. It does not
authorize `POST /api/v1/experiments`, any candle read, any backtest, any
validation/OOS action, or any lifecycle transition beyond initial creation.

**B response:** `B: [ ] B1   [ ] B2   [ ] B3`

---

## C. Registration-Only Support

### C.1 Question

Does the owner require a registration-only capability, or does the owner accept
the current execute-on-submit experiment model?

### C.2 Verified current state

Registration-only is **not available**:

- `EXPERIMENT_STATES` contains no `REGISTERED` state.
- `ExperimentOrchestrationService` has no `register()` method.
- `POST /api/v1/experiments` is documented and implemented as "Validate,
  execute and evaluate one immutable experiment definition."
- `submit()` loads candles, computes the dataset identity, calls
  `run_backtest(...)`, persists a run, and evaluates it in the same request.
- A rejected submission still persists an `ExperimentRecord` with
  `status=REJECTED`; even that path does not freeze a definition without
  attempting validation and data access.

`docs/STAGE3O_REGISTRATION_READINESS.md` claimed that `POST /api/v1/experiments`
created a `DRAFT` record without executing. That claim is inaccurate for the
current code. Stage 3P corrected it, Stage 3Q re-confirmed the correction, and
Stage 3R re-verifies it.

### C.3 Options

- **C1 — No registration-only capability required.** Accept the current model:
  the single approved execution under D would register and execute in one
  request. There is no separate freeze step to inspect before execution.
- **C2 — Require registration-only support.** Authorize separate future
  implementation work to add a freeze-only lifecycle and a distinct execution
  action. This decision authorizes **design and implementation only**; it does
  not authorize any experiment submission or backtest, and it does not approve
  D. A new lifecycle state, endpoint, authorization gate, migrations, and tests
  would need their own review.
- **C3 — Reject registration-only work.** Do not add the capability. If D is
  later approved, it must use the existing execute-on-submit path, unless the
  owner chooses C2 first.

### C.4 Effect and limits

C is independent of A and B. C2 does not make D available immediately; it
creates a separate implementation project. C1 or C3 does not itself authorize
D.

**C response:** `C: [ ] C1   [ ] C2   [ ] C3`

---

## D. Backtest Execution Authorization

### D.1 Question

Does the owner authorize exactly one fixed-parameter research backtest on the
approved hypothesis, using the configuration below and no validation or OOS
access?

### D.2 Proposed request

| Field | Proposed value |
| --- | --- |
| Endpoint | `POST /api/v1/experiments` (registers and executes in one request) |
| Strategy | `donchian_breakout` |
| Symbol | `BTCUSDT` |
| Timeframe | `1h` |
| Start | `2021-01-01T00:00:00Z` (inclusive) |
| End | `2024-01-01T00:00:00Z` (exclusive) |
| Initial capital | `100000000` |
| Accounting currency | `USDT` |
| `lookback` | `20` |
| `exit_lookback` | `10` |
| `stop_fraction` | canonical string `"0.02"` |
| `target_multiple` | canonical string `"2"` |
| `risk_fraction` | canonical string `"0.01"` |
| `fee_rate` | `0.001` |
| `spread_rate` | `0.0002` |
| `slippage_rate` | `0.0001` |
| `latency_bars` | `1` |
| `cost_scale` | `1` |
| `allow_short` | `false` |
| Mode | `research` |
| Risk limits | `null` (strategy/engine sizing path) |
| Evaluation settings | defaults: 2,000 resamples, 0.95 confidence, seed 20,240,101, 30 minimum inference trades, method `3d.1` |
| `hypothesis_id` / `hypothesis_version` | The exact values returned by B |
| `replay` | `false` |
| `max_candles` | **Not fixed by prior documents. Must be set explicitly by the owner.** |

The fixed strategy parameters and costs above are unchanged from the prior
proposal. Stage 3R does not alter them.

### D.3 Blocking implementation detail: `max_candles`

`ExperimentSubmission.max_candles` defaults to `5000`. The candle loader applies
`ORDER BY open_time DESC ... LIMIT max_candles` and then reverses the rows, so a
limit smaller than the number of stored bars selects the **most recent** rows in
the requested interval and silently drops the earlier rows.

For a three-year `1h` interval the expected bar count is `26,280` before any
dataset gaps. With the default `max_candles=5000`, the run would cover only
roughly the last 5,000 hours of the interval, not `[2021-01-01, 2024-01-01)`.

Therefore D cannot be authorized as an exact full-interval run until the owner
sets `max_candles` explicitly. The loader accepts up to `100,000`. Stage 3R
recommends `30000` as a conservative operational value that covers the expected
count, but the owner must confirm the value. This is an operational loading
parameter, not a strategy parameter or a cost change.

### D.4 Runtime data source caveat

The experiment pipeline reads candles from the PostgreSQL market-data tables,
not from `backend/data/datasets/BTCUSDT-1h-20210101-20260901.json`. The manifest
SHA-256 identifies the dataset file, not the database rows. Before execution, the
owner or operator must verify that the database actually contains the required
BTCUSDT `1h` rows for the selected interval and that their provenance matches
the intended dataset. Stage 3R did not query or read any market data.

### D.5 Warm-up and boundary behavior

- The strategy returns `HOLD` until at least `lookback + 1` = 21 bars exist.
- The simple development path does not automatically exclude a warm-up window
  from reported performance.
- The engine force-closes any open position at the final close, so a
  boundary-spanning trade can enter the reported result.
- The owner should either accept this existing behavior explicitly or require
  a reviewed change before execution. Stage 3R does not change it.

### D.6 Expected outputs if authorized

- One immutable experiment record with the frozen configuration and hypothesis
  binding.
- One backtest run with a dataset identity, strategy identity, cost assumptions,
  and trade ledger.
- One run manifest. For this strategy the manifest's runtime
  `source_sha256` is expected to be the function-source hash
  `caff67ce7bcf89a1f8e39fa31af4e1f322e8a91be44ec76feb0f6d242539745d`, while the
  file-level SHA-256 of `baselines.py` is
  `6374b66e450b6eb8c82f5f238d56cdd81b024629af2e0b069847922da6a960a2`. These
  identify the same reviewed source at different granularity.
- One evaluation report with reconciliation status.

### D.7 Options

- **D1 — Authorize exactly one run.** Authorize one `POST /api/v1/experiments`
  request with the D.2 configuration after A, B, and E are resolved, the
  database data presence is verified, and `max_candles` is set explicitly to a
  full-interval-covering value (recommended `30000`).
- **D2 — Authorize a modified run.** Specify the exact changed interval,
  configuration, costs, or loading parameters. A modified definition is a new
  decision and must not be treated as D1.
- **D3 — Do not authorize execution.** No experiment request is sent.

### D.8 Effect and limits

D1 authorizes **one** research backtest only. It does not authorize validation,
walk-forward, OOS, Gate 2, Gate 5, optimization, parameter search, a second
replay, paper trading, live trading, exchange access, or any reserved-interval
data access. It does not create a profitability or robustness claim.

**D response:** `D: [ ] D1 (max_candles = ______)   [ ] D2 (changes: ______)   [ ] D3`

---

## E. PostgreSQL Startup and Migration

### E.1 Question

Does the owner authorize starting the btcbot PostgreSQL service and applying the
migration chain so hypothesis and experiment records can be persisted?

### E.2 Verified current state

| Item | Value |
| --- | --- |
| Compose service | `postgres:16-alpine`, database/user/password `btcbot`, port `5432`, named volume `postgres_data`, `pg_isready` health check |
| Backend dependency | `depends_on: postgres: condition: service_healthy` |
| Application default | `postgresql+asyncpg://btcbot:btcbot@localhost:5432/btcbot` |
| `.env.example` | matches the application default |
| Alembic code head | `20261201_0011` (single linear head) |
| Running btcbot PostgreSQL | none observed |
| Runtime database revision | not verified |
| Test database | `sqlite+aiosqlite:///:memory:` only; not evidence of PostgreSQL readiness |

### E.3 Exact owner procedure

```bash
cd /home/hakbari/projects/btcbot
docker compose up -d postgres
docker compose ps postgres          # expect "healthy"
```

Apply the migration chain once, after confirming the target database is the
intended one:

```bash
cd /home/hakbari/projects/btcbot/backend
DATABASE_URL='postgresql+asyncpg://btcbot:btcbot@localhost:5432/btcbot' \
  ../.venv/bin/alembic upgrade head
```

The Stage 3Q document also showed `docker compose exec backend alembic upgrade
head`. That form only works when the `backend` container is already running.
Starting only `postgres` does not start `backend`, so the host command above (or
an explicitly started backend container) is the reliable path.

**Persistent-database warning:** If the target volume already contains a
database that matters, take a backup before `alembic upgrade head`. Stage 3R
neither starts the service nor applies any migration.

### E.4 Options

- **E1 — Start PostgreSQL only.** Start the service and confirm `healthy`.
  Do not apply migrations. B and D remain blocked unless the runtime revision
  is separately verified as current.
- **E2 — Start PostgreSQL and apply migrations.** Start the service and run
  `alembic upgrade head` once, after the backup check. This satisfies the
  database prerequisite for B and D, but does not itself create a hypothesis or
  authorize an experiment.
- **E3 — Do not start PostgreSQL.** No service is started, no migration is
  applied, and B and D remain blocked.

### E.5 Effect and limits

E authorizes operational database work only. It does not create a hypothesis
record, register or execute an experiment, read market data, or authorize any
research action. E2 does not imply B or D.

**E response:** `E: [ ] E1   [ ] E2 (backup checked: ______)   [ ] E3`

---

## 2. Decision Dependencies

The decisions are separate, but some depend on earlier outcomes:

| Decision | Can be resolved independently? | Blocked or changed by |
| --- | --- | --- |
| **A** hypothesis approval | Yes | nothing |
| **B** hypothesis record creation | No | A must be approved; E2 must have made the database current |
| **C** registration-only | Yes | nothing; C2 creates separate future work |
| **D** backtest execution | No | A, B, E2, explicit `max_candles`, and verified database data presence |
| **E** PostgreSQL startup/migration | Yes | nothing |

Recommended resolution order: **A → E → B → D**, with **C** resolved at any
point. If A is rejected, B and D do not become applicable. If E is not
authorized, B and D remain blocked. If C2 is selected, D still requires the
current execute-on-submit path unless the separate registration-only project is
completed, reviewed, and separately approved.

---

## 3. Boundaries That No Decision Can Override

None of A–E authorizes any of the following:

- validation, walk-forward, temporal validation, OOS, Gate 2, or Gate 5;
- access to the reserved interval `[2024-07-01T00:00:00Z, 2026-09-01T00:00:00Z)`;
- reading, scanning, decoding, or querying market data beyond the bounded run
  explicitly authorized under D;
- optimization, parameter search, automated discovery, or ML-based selection;
- a second backtest, a replay, a batch, or a comparison run;
- paper trading, live trading, exchange connectivity, or order submission;
- changing strategy parameters, cost assumptions, thresholds, authorization
  gates, or governance requirements;
- rewriting historical research records or prior stage documents;
- claiming profitability, edge, robustness, or deployment readiness.

The existing research-only authorization gate remains deny-by-default, and no
decision in this package changes it.

---

## 4. Owner Response Template

Return all five lines. They are independent; do not combine them into a single
approval.

```text
A: [ ] A1   [ ] A2 (changes: ______)   [ ] A3
B: [ ] B1   [ ] B2   [ ] B3
C: [ ] C1   [ ] C2   [ ] C3
D: [ ] D1 (max_candles = ______)   [ ] D2 (changes: ______)   [ ] D3
E: [ ] E1   [ ] E2 (backup checked: ______)   [ ] E3

Additional instructions:
```

A valid approval must identify the selected option for each decision. A reply
that only says "approved", "go ahead", or "proceed" does not resolve A–E and
must not be treated as authorization for any operation.

---

## 5. Attestation

Stage 3R prepared this package by reading governance documents, inspecting the
current code, and running synthetic-fixture tests. During Stage 3R:

- no hypothesis record was created;
- no experiment was registered, submitted, or executed;
- no backtest, validation, walk-forward, OOS, Gate 2, or Gate 5 operation was
  performed against market data;
- no market-data file, dataset, database candle table, or reserved interval was
  read, scanned, decoded, or queried;
- no PostgreSQL service was started, stopped, reset, or migrated;
- no strategy parameter, cost assumption, threshold, or authorization gate was
  changed;
- no paper or live trading was enabled.

The package is ready for the owner's five separate decisions. It is not an
authorization, and it is not evidence of profitability, edge, or readiness for
deployment.

**AWAITING OWNER DECISIONS — NOTHING AUTHORIZED — NOTHING EXECUTED**

