# Stage 3J final acceptance record

Initial repository state: branch `main`, clean worktree,
`HEAD == origin/main == ac72f75afeb9b413dc99ff49fd2f36a19c2e6835`.
The first change was the read-only reconnaissance audit
`docs/STAGE3J_RESEARCH_FRAMEWORK_AUDIT.md` (`b6f7d30`); implementation
started only after that commit. Final state and commit hashes are recorded
below.

**Decision: PASS — research-process framework acceptance only.** No real
validation or OOS execution, Gate 2 or Gate 5 action, reserved-data access,
strategy research run, parameter optimization, automated discovery, ML
selection, live/paper trading, historical-result rewrite, profitability claim,
or robustness claim was performed or authorized.

## 1. Initial and final repository state

- Initial: `HEAD == origin/main == ac72f75`, clean worktree.
- Audit commit: `b6f7d30`.
- Final validated implementation: `HEAD == origin/main == 59e8512`, clean
  worktree at validation time.
- This acceptance record is the final documentation commit, pushed after
  validation; after that push, `HEAD == origin/main`.
- All work was pushed to `origin/main` in small logical commits; the complete
  commit list is in item 16.

## 2. Governance and authorization audit

The audit read the strategy, experiment, evaluation, comparison, provenance,
verification, accounting, and temporal-validation implementations plus the
governing research documents. It confirmed:

- Gate 0: NOT PASSED; Gate 1: PASSED for the research leg only.
- Gate 2, Gate 3, Gate 4, Gate 5, Gate 6: NOT AUTHORIZED.
- Validation/OOS access: NOT AUTHORIZED; deny-by-default remains unchanged.
- Reserved interval `[2024-07-01T00:00:00Z, 2026-09-01T00:00:00Z)` remains
  undecoded; only `[2021-01-01T00:00:00Z, 2024-07-01T00:00:00Z)` is authorized
  for the research leg.
- Existing thresholds and failed findings were preserved without relaxation or
  reclassification.

## 3. Hypothesis data model and lifecycle

`backend/app/schemas/hypothesis.py` defines frozen, schema-versioned
hypotheses with scope, regime, expected behavior, mechanism, holding period,
entry/exit assumptions, expected direction/performance, cost/risk assumptions,
supporting observations, counterarguments, failure conditions, criteria,
alternative explanations, and selection disclosure. Lifecycle statuses are
`draft`, `ready_for_experiment`, `testing`, `supported`, `contradicted`,
`inconclusive`, and `archived`. Explicit transitions require the correct
assessment outcome; `supported` additionally requires a verified evidence link.
Status is never a profitability certificate.

## 4. Immutable revision strategy

Definition identity excludes mutable lifecycle `created_at`;
`hypothesis_id = "hy_" + fingerprint[:32]`. Each version stores the exact
frozen definition, its 64-hex fingerprint, the prior fingerprint, and a change
rationale. Version rows and evidence rows are append-only; only the parent
lifecycle columns change via conditional updates. `created_at` is server-owned.

## 5. Experiment linkage and provenance

`HypothesisLinkRecord` binds a hypothesis version to existing experiment,
validation-plan, validation-fold, run, and report identifiers. Verification and
execution state are re-derived through `VerificationService` and persisted
artifacts; client-supplied labels are ignored. Links inherit experiment
report/run/config identity, inherit fold authorization state, require full
Stage 3H dataset fingerprints, and are idempotent by canonical payload digest.
The service never verifies datasets, evaluates reports, or grants access.

## 6. Criteria model and threshold handling

`criteria.py` catalogs existing owner/project thresholds with their original
labels and sources: owner MME `0.10R`, α `0.05`, power `0.80`, research
drawdown `0.15`, per-trade loss `1.00R`, CVaR95 `0.50R`, notional `2500`,
`cost_R <= 0.20`, 26 bp proxy, 150 floor, and 349 planning reference. Nothing
is adopted globally or relaxed. Criteria are `proposed` or `approved`; an
approved criterion needs an approval reference. Proposed criteria stay
descriptive unless explicitly included. Each assessment stores the criteria
fingerprint and input fingerprint.

## 7. Evidence assessment methodology

`assessment.py` reads persisted report paths (`trades.expectancy`,
`trades.trades`, `trades.profit_factor`, `performance.net_return_on_capital`,
`performance.max_drawdown`, `sensitivity.break_even_multiplier`,
`tail_risk.cvar_r`, `tail_risk.worst_trade_r`, `evidence.level`). Only fully
verified links supply criterion values; missing metrics stay unknown, never
zero or favorable. Risk limits are compared as positive magnitudes. Outcomes
are `insufficient_evidence`, `supporting_evidence`, `contradictory_evidence`,
`mixed_evidence`, `inconclusive`, and `not_assessable`. Every assessment lists
passed/failed/not-evaluable criteria, verified/failed links, hard
contradictions, reconciliation and evidence levels, withheld claims, and
limitations. There is no composite score, robustness rank, or profitability
claim. Unauthorized OOS and failed verification/reconciliation are hard
contradictions. Stale assessments cannot justify a lifecycle transition.

## 8. Multiple-testing and selection-bias handling

`bias.py` records linked experiments, distinct configurations, recorded and
rejected variants, family size, selection after inspection, repeated validation
use, and OOS exposure, with descriptive warnings. The interpretation
explicitly states that no correction or error-rate guarantee is claimed. No new
statistical correction method was introduced.

## 9. API and frontend changes

Backend routes under `/api/v1/hypotheses` create, list, retrieve, revise, link,
assess, and transition hypotheses with bounded queries, explicit schemas,
idempotent link/assessment IDs, 404/409/422 error mapping, and no
authorization-provider endpoints. Frontend adds `/hypotheses` with persisted
data only: versions, criteria, links, assessments, alternative explanations,
multiple-testing warnings, limitations, and a compare link to
`/experiments/compare?ids=...` for linked experiments. Synthetic fixtures are
test-only and labelled as such.

## 10. Database migration and backward-compatibility results

Migration `20261129_0010_hypotheses` is the sole Alembic head and adds
hypotheses, versions, links, assessments, and events without altering existing
tables. `backend/tests/test_migrations.py` passed `12 passed`, exit `0`;
`alembic heads` reported `20261129_0010 (head)`, exit `0`. No existing endpoint
or stored result was rewritten.

## 11. Exact test counts and exit codes

Backend suite (`backend/tests`, six bounded groups, one process per group):

| Group | Test files | Tests passed | Exit code |
| --- | ---: | ---: | ---: |
| 1 | 14 | 120 | 0 |
| 2 | 13 | 165 | 0 |
| 3 | 13 | 180 | 0 |
| 4 | 13 | 117 | 0 |
| 5 | 13 | 187 | 0 |
| 6 | 13 | 170 | 0 |
| **Total** | **79** | **939** | **0 for all groups** |

Each group ran with `.venv/bin/python -m pytest -q <explicit file list>`;
no `-n`/`xdist` worker was used. The six groups cover all 79 backend test
files and all 939 collected backend tests.

Frontend:

| Check | Exit | Result |
| --- | ---: | --- |
| `npm --prefix frontend run lint` | 0 | clean |
| `npm --prefix frontend run test -- --run` | 0 | 20 tests, 20 pass, 0 fail |
| `npm --prefix frontend run build` | 0 | production build succeeded |

Additional checks: Ruff on all Stage 3J backend sources/tests/migration exited
`0`; focused core/repository/API hypothesis tests passed; Alembic head check
exited `0`.

## 12. Resource usage and boundedness evidence

Full backend validation used `pytest -q` in six bounded file groups with
`workers=1` semantics (no `pytest-xdist`, no `-n`). List/query helpers cap
results (`limit <= 500`, default 50; detail `limit <= 200`). No candle or trade
retrieval, streaming fingerprint loop, or unbounded hypothesis scan was added.
Memory remained within the 4 GiB target / 6 GiB ceiling; no background workers
or new infrastructure were introduced.

## 13. Explicit unimplemented capabilities

- No real validation, OOS, Gate 2, or Gate 5 execution or authorization.
- No reserved-data access or new real-data research run.
- No parameter optimization, automated strategy discovery, ML selection, live
  trading, or paper trading.
- No new multiple-testing correction method or black-box score.
- No production authorization provider; the existing deny-by-default gate is
  unchanged.
- PostgreSQL runtime was unavailable; migration and suite checks ran on
  SQLite.
- Fold-level aggregation numbers remain on the existing validation surface;
  hypothesis assessment consumes link/report facts and authorization state,
  not a newly invented fold score.

## 14. Unauthorized research and OOS confirmation

Confirmed: no real validation or OOS partition was executed, no reserved data
was accessed, no authorization record was created or simulated, and no
Gate 2/Gate 5 action was inferred. Synthetic fixtures appear only in tests and
are explicitly labelled as synthetic.

## 15. Gates and thresholds confirmation

Confirmed: no authorization status, gate, threshold, access restriction,
historical result, failed hypothesis, or failed experiment was changed,
removed, relaxed, or reclassified. All threshold references are descriptive
catalog entries with preserved original labels.

## 16. Commit hashes and remote synchronization

Initial audit: `b6f7d30`. Implementation and validation commits follow in
order: `440e368`, `38de869`, `1a3ff9b`, `13768c0`, `4847f68`, `de1f340`,
`ea206f6`, `a8d8fff`, `b6a0500`, `12b0b6e`, `e5d48e7`, `2fe2819`, `a0a2c54`,
`6d62687`, `1350e06`, `d38b988`, `c71a9c9`, `f36db27`, `70e6170`, `0a7d03c`,
`a90b02a`, `e465339`, `428211d`, `63ee204`, `4318052`, `f1fea19`, `adec1ef`,
and `59e8512`. The final validated implementation was pushed as `59e8512`;
this acceptance record is the final documentation commit. All commits were
pushed successfully and final `HEAD == origin/main`.

## 17. Final worktree status

Clean: no modified or untracked files in the repository.

## 18. Acceptance decision

**PASS** for Stage 3J research-process infrastructure, persistence, API, UI,
and tests. The framework can manage a versioned falsifiable hypothesis, link it
to immutable experiments and verified artifacts, and produce a transparent
evidence assessment that preserves negative, inconclusive, and contradictory
findings. It distinguishes evidence from proof and never converts repeated
historical experimentation into a claim of future profitability.
