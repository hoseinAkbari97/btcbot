# Stage 3J research framework reconnaissance audit

## Initial repository state

- Branch: `main`.
- Worktree: clean.
- `HEAD`: `ac72f75afeb9b413dc99ff49fd2f36a19c2e6835`.
- `origin/main`: identical to `HEAD`.
- This audit is read-only; it changes no authorization, gate, threshold,
  access restriction, dataset, historical result, or runtime behavior.

## 1. Implementations reviewed

- Strategy contracts and registration: `services/backtest/registry.py`,
  `services/strategy/contract.py`, `services/strategy/adapter.py`,
  `services/provenance/strategy.py`.
- Experiments and backtests: `models/experiment.py`,
  `schemas/experiment.py`, `repositories/experiment.py`,
  `services/experiment/service.py`, `services/backtest/runner.py`,
  `services/backtest/engine.py`, `api/routes/experiment.py`.
- Evaluation and comparison: `services/evaluation/*`,
  `services/backtest/comparison.py`.
- Accounting: `services/accounting/model.py`,
  `services/evaluation/reconciliation.py`, `models/backtest.py`.
- Provenance and verification: `services/provenance/*`,
  `services/evaluation/provenance.py`, `models/provenance.py`,
  `api/routes/experiment.py` verification route.
- Temporal validation: `schemas/validation.py`, `services/validation/*`,
  `models/validation.py`, `repositories/validation.py`,
  `api/routes/validation.py`.
- API/schema/migration/frontend conventions: current routers, Stage 3I API
  schemas, `models/base.py`, `alembic/versions/20261129_0009_validation_plans.py`,
  `frontend/src/pages/Validation.tsx`, and related helpers.

## 2. Governing constraints confirmed

There is no Stage 3J authorization in the repository. Stage 3I PASS was
framework-only, and the current gate state remains:

- Gate 0: NOT PASSED.
- Gate 1: PASSED for the research leg only.
- Gate 2: NOT AUTHORIZED and currently unregistrable; no primary hypothesis,
  exit/holding policy, or independent auditor is registered.
- Gate 3, Gate 4, Gate 5, and Gate 6: NOT AUTHORIZED.
- Validation/OOS access of any kind: NOT AUTHORIZED.
- No validation/OOS date split is fixed; the reserved interval
  `[2024-07-01T00:00:00Z, 2026-09-01T00:00:00Z)` remains undecoded.
- Only the development block
  `[2021-01-01T00:00:00Z, 2024-07-01T00:00:00Z)` is authorized for the
  research leg.

Authoritative sources include `RESEARCH_GOVERNANCE_PROTOCOL.md`,
`STAGE2ZD_AUTHORIZATION_BOUNDARY.md`,
`STAGE2ZC_DEVELOPMENT_VALIDATION_OOS_RANGE_AND_HASH_RECORD.md`,
`STAGE2ZK_OWNER_DECISION_RECORD.md`, `STAGE3I_TEMPORAL_VALIDATION_AUDIT.md`,
and `STAGE3I_FINAL_ACCEPTANCE.md`.

Sample size is a derivation, not an inherited count: owner MME `0.10R`,
α 5%, power 80%, and `≈785` is illustrative only pending `σ`, `DE`, and
`p_exec`. Non-overlap is not independence. `cost_R <= 0.20` and 26 bp are
frozen project assumptions, not owner-derived economic sufficiency or measured
Nobitex cost. Candidates A–D remain feasibility failures; no failed result may
be reclassified as a success. No one-look rule, gate, threshold, verdict, or
failed hypothesis may be reopened by this stage.

## 3. What the platform already supports

- Immutable experiment definitions, idempotency, lifecycle, replay lineage,
  and bounded batch submission.
- Existing backtest engine and runner with strategy registry/adapter, costs,
  risk limits, latency, and accounting versioning.
- Read-only evaluation producing run-level evidence levels, trade/tail/cost
  statistics, reconciliation, and stable report digests.
- Strict read-only comparison of compatible persisted runs; incompatible
  assumptions are rejected rather than averaged.
- Stage 3H streaming dataset identity, immutable run manifests, and
  verification statuses. Verification is integrity evidence only.
- Stage 3I immutable plans, ordered half-open partitions, bounded
  walk-forward folds, partition-scoped execution, deny-by-default gate, and
  transparent aggregation with no robustness score.
- Append-only persistence conventions, canonical fingerprints, bounded reads,
  and a single linear Alembic head (`20261129_0009`).

## 4. Missing capabilities without duplicating services

- No hypothesis domain object, lifecycle, identity, fingerprint, or revision
  chain exists.
- No immutable link from experiments/runs/reports/folds to a hypothesis
  version; manifests do not carry hypothesis intent.
- No explicit proposed-versus-approved criterion model or criterion version.
- No hypothesis-level evidence assessment that consumes existing evaluation,
  reconciliation, verification, authorization, and fold-aggregation facts.
- No multiple-testing/selection-bias disclosure tied to hypotheses.
- No API/UI surface for hypotheses, revisions, linked experiments, or
  transparent evidence summaries.

Stage 3J must wrap and reference these existing services. It must not
duplicate backtest execution, evaluation metrics, statistical comparison,
dataset fingerprinting, verification, or authorization logic.

## 5. Implementation boundary

The next changes will add a small, append-only hypothesis slice: schemas,
fingerprinted immutable versions, lifecycle transitions, experiment links,
transparent assessment, bounded API, and a read-only frontend workspace. The
framework will use synthetic fixtures only for tests. It will not execute
validation/OOS, access reserved data, change gates or thresholds, optimize
parameters, add automated discovery/ML selection, trade, rewrite history, or
turn evidence into a profitability claim.

Implementation begins only after this audit commit.
