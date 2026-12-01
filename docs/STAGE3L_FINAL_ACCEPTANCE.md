# Stage 3L final acceptance record

Initial repository state: branch `main`, clean worktree,
`HEAD == origin/main == 78c7f18fe0503e7892bb1b8dbb40e78d29e3475c`.
Stage 3K left the platform **READY WITH CONDITIONS**, not authorized to execute
research. Stage 3L is a remediation-only milestone: verify feasibility, bind
hypotheses to experiments, document the owner checklist, and commit/push in
small logical changes.

**Decision: PASS for Stage 3L remediation scope only.** The Stage 3K proposal
remains **blocked and not authorized**. No real backtest, experiment,
validation fold, walk-forward, OOS, Gate 2/Gate 5 action, paper/live trading,
order submission, restricted/reserved data access, parameter search, or
ML/AI selection was performed or enabled.

## 1. Repository state and commit sequence

- Initial: `HEAD == origin/main == 78c7f18`, clean worktree.
- Validated implementation: `bb44dfa`, then three documentation-only commits.
- This acceptance record is the final documentation commit. After it is pushed,
  `HEAD == origin/main` on `main`; the exact final hash is reported in the
  completion summary.

Stage 3L commits in order:

| Hash | Subject |
| --- | --- |
| `663493b` | add optional immutable hypothesis binding columns |
| `2700526` | resolve and expose hypothesis bindings |
| `f9d930a` | display immutable hypothesis bindings in UI |
| `bb44dfa` | cover immutable hypothesis bindings with tests |
| `97d3efb` | record Stage 3L feasibility findings |
| `8d9fc6a` | specify Stage 3L binding design |
| `b366c38` | add Stage 3L owner checklist |

## 2. Feasibility outcome

Evidence is in `docs/STAGE3L_FEASIBILITY_AND_COMPATIBILITY.md`.

- `donchian_breakout` exists, is registered, and has defaults matching the
  proposal. Entry/stop/target/exit semantics were verified by code inspection.
- `1h` (`Timeframe.H1`) is supported.
- **BTC/IRT is unsupported by the inspected provider path.** Kraken has no IRT
  quote asset; the project defaults and scheduler are BTCUSDT/USDT-centric. No
  BTCUSDT substitution was made.
- **Decimal parameter transport is unsupported.** `stop_fraction`,
  `target_multiple`, and `risk_fraction` are `Decimal` in the strategy, but
  JSON experiment parameters arrive as `float`/`int`/`str` and are passed to
  the constructor without coercion. Stage 3L documents this blocker; it does
  not add coercion.
- Warm-up is `lookback + 1` bars and is not automatically excluded from the
  evaluated window. The stop is based on the entry-bar low; target depends on
  the computed risk per unit; `risk_fraction` meaning depends on engine sizing.
- Runtime PostgreSQL was unavailable. No data presence or current-revision
  check could be completed. No database was started, reset, migrated, seeded,
  downgraded, or otherwise touched.

The proposal cannot be executed as written. Any BTC/IRT path or BTCUSDT
alternative requires a separate, explicitly approved proposal.

## 3. Binding implementation

Evidence is in `docs/STAGE3L_PREREGISTRATION_DESIGN.md`.

- Optional `hypothesis_id` and `hypothesis_version` are accepted at submission;
  both or neither are required. The service resolves and stores
  `hypothesis_definition_fingerprint` from the exact immutable version.
- Invalid, missing, mismatched, or fingerprint-inconsistent references are
  rejected at the `hypothesis` stage before candle access or execution.
- Binding is copied into the frozen configuration and dedicated nullable
  columns. `configuration_fingerprint` includes the two client-supplied fields.
  Lifecycle transitions do not rewrite the binding.
- The run manifest records `market.hypothesis` with the same triple, using
  `definition_fingerprint` for the resolved value.
- Experiment list/detail/status/evaluation responses and the frontend detail
  view expose the triple; the form requires both client fields or neither and
  states that binding never grants authorization.
- Migration `20261201_0011` adds three nullable columns and one non-unique
  index. Historical rows are not backfilled. No foreign key was added, avoiding
  destructive cascade behavior and preserving historical compatibility.
- Hypothesis lifecycle status is deliberately ignored. Binding does not
  approve, authorize, change status, create hypothesis links, or create an
  execution path.

## 4. Owner checklist

`docs/STAGE3L_PRE_EXPERIMENT_CHECKLIST.md` records 15 owner-facing items with
explicit stop conditions. Key non-complete items are instrument/provider
compatibility (blocked), typed parameter transport (blocked), dataset and
accounting review, exact hypothesis/definition approval, runtime DB readiness,
and explicit authorization. The checklist states that it does not grant
authorization.

## 5. Validation

### Backend suite

All backend tests ran in eight bounded single-process groups via
`.venv/bin/python -m pytest -q <explicit file list>`. No `pytest-xdist`, `-n`,
parallel worker, or retry was used. Collection reported 945 tests across 80
files.

| Group | Files (under `backend/tests/`) | Tests passed | Exit |
| ---: | --- | ---: | ---: |
| 1 | `test_accounting_persistence`, `test_accounting_reconciliation`, `test_api`, `test_backtest_api`, `test_backtest_baselines`, `test_backtest_comparison`, `test_backtest_costs`, `test_backtest_distributions`, `test_backtest_engine`, `test_backtest_metrics` | 184 | 0 |
| 2 | `test_backtest_registry`, `test_backtest_risk`, `test_binance_provider`, `test_bootstrap_weighting`, `test_checkpoint_resume`, `test_dataset_verification`, `test_derived_levels`, `test_episodes`, `test_equal_level_clustering`, `test_evaluation_config` | 156 | 0 |
| 3 | `test_evaluation_end_to_end`, `test_evaluation_evidence`, `test_evaluation_metrics`, `test_evaluation_montecarlo`, `test_evaluation_robustness`, `test_evaluation_service`, `test_event_measurement_contract`, `test_experiment_curves`, `test_experiment_hypothesis_binding`, `test_experiment_pipeline` | 101 | 0 |
| 4 | `test_hardening_completion`, `test_hypothesis_api`, `test_hypothesis_core`, `test_hypothesis_repository`, `test_ingestion`, `test_input_fingerprint_identity`, `test_kraken_provider`, `test_liquidity_causality`, `test_liquidity_differential`, `test_lookahead_audit` | 77 | 0 |
| 5 | `test_manifest_repository`, `test_migrations`, `test_monte_carlo_export`, `test_outcome_contract`, `test_provenance_canonical`, `test_provenance_dataset`, `test_provenance_manifest`, `test_provenance_market_data`, `test_provenance_strategy`, `test_report_verification` | 92 | 0 |
| 6 | `test_research_compression`, `test_research_events`, `test_research_target_grid`, `test_research_zones`, `test_resource_limits`, `test_resume_event_log`, `test_scheduler`, `test_segment_equivalence`, `test_setup1`, `test_setup1_runner` | 182 | 0 |
| 7 | `test_split_filter`, `test_storage`, `test_strategy_architecture`, `test_streaming`, `test_sweep_differential`, `test_sweep_windowing`, `test_upsert_chunking`, `test_validation`, `test_validation_aggregation`, `test_validation_api` | 103 | 0 |
| 8 | `test_validation_authorization`, `test_validation_integration`, `test_validation_partition_loader`, `test_validation_partition_schema`, `test_validation_partitions`, `test_validation_plans`, `test_validation_repository`, `test_validation_service`, `test_validation_walk_forward`, `test_verification_api` | 50 | 0 |
| **Total** | **80 files** | **945** | **0 for every group** |

Focused new/updated checks also passed:

| Command | Result | Exit |
| --- | --- | ---: |
| `.venv/bin/python -m pytest -q backend/tests/test_experiment_hypothesis_binding.py` | 4 passed | 0 |
| `.venv/bin/python -m pytest -q backend/tests/test_migrations.py` | 14 passed | 0 |
| `.venv/bin/python -m ruff check` on the seven Stage 3L backend files | clean | 0 |

A whole-tree `.venv/bin/python -m ruff check backend` reported 152 pre-existing
findings in files not touched by Stage 3L and exited `1`. No unrelated lint debt
was changed in this remediation-only milestone.

### Frontend

| Command | Result | Exit |
| --- | --- | ---: |
| `npm --prefix frontend run lint` | clean | 0 |
| `npm --prefix frontend run test -- --run` | 21 passed, 0 failed | 0 |
| `npm --prefix frontend run build` | production build succeeded | 0 |

### Repository and runtime checks

| Check | Result | Exit |
| --- | --- | ---: |
| `git diff --check` | clean | 0 |
| `cd backend && ../.venv/bin/python -m alembic heads` | `20261201_0011 (head)` | 0 |
| `cd backend && ../.venv/bin/python -m alembic current` | connection refused at `127.0.0.1:5432` | 1 |
| Read-only TCP checks to `127.0.0.1:5432` and `postgres:5432` | refused / name not resolvable | 0 (script completed) |
| `docker compose ps` | no services running | 0 |

These checks verify repository/tooling state only. They do not authorize or
prepare execution of any experiment.

## 6. Boundedness and resource use

- Backend validation used one process per explicit file group; no parallel test
  workers or new background workers were introduced.
- Added queries are bounded: the new index supports exact-version lookup; no
  new streaming, scan, or unbounded fetch path was added.
- Migration tests run on temporary SQLite files only. No real dataset was read.
- Memory remained within the established resource posture; no infrastructure
  was started.

## 7. Explicit confirmations

- No real experiment, backtest, validation fold, walk-forward, or OOS execution.
- No Gate 2 or Gate 5 action and no authorization record.
- No reserved or restricted data was accessed, decoded, inspected, or consumed.
- No authorization gate, approval requirement, evidence threshold, governance
  rule, or historical record was changed.
- No optimization, parameter search, automated discovery, ML/AI selection, or
  black-box ranking was introduced.
- No paper/live trading, exchange connectivity, or order submission was enabled.
- No synthetic result was presented as empirical evidence.
- No hypothesis status was changed and no experiment was approved by this work.
- Stage 3M, the first experiment, and its execution were not started.

## 8. Final status

Stage 3L remediation is complete under the stated constraints. The Stage 3K
proposal remains **NOT AUTHORIZED and INFEASIBLE AS WRITTEN**. Owner review must
resolve the blocked instrument/provider and parameter-typing findings, verify
runtime environment/data readiness, and grant explicit approval before any
future experiment definition can be considered.
