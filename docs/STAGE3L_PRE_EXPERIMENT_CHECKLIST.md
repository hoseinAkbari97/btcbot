# Stage 3L pre-experiment checklist

**Owner-facing checklist. This checklist does not grant authorization. No experiment/backtest/validation/OOS may run without explicit owner authorization.**

| # | Item | Status | Evidence / owner action | Stop condition |
| ---: | --- | --- | --- | --- |
| 1 | Repository revision identified | Verified | Stage 3L final acceptance records branch `main`, exact `HEAD`, clean worktree, and `HEAD == origin/main` after push. | Do not proceed if worktree is dirty or revision is ambiguous. |
| 2 | Strategy version/source identity identified | Partially verified | Feasibility matrix records `donchian_breakout` code identity, registered version, and exact parameter names. No run was performed, so no runtime source hash exists yet. | Stop if strategy code differs from the reviewed revision. |
| 3 | Exact immutable hypothesis version recorded | Requires owner action | Stage 3L added optional binding fields and fingerprint resolution. No hypothesis was created or selected for the Stage 3K proposal. | Stop if hypothesis is edited after review; create a new version instead. |
| 4 | Exact immutable experiment definition recorded | Requires owner action | Schema/config/fingerprint freeze symbol, timeframe, period, capital, costs, sizing, parameters, evaluation settings, and optional binding. Owner must approve one exact definition. | Stop if any field changes after approval; create a new experiment definition. |
| 5 | Instrument/timeframe compatibility verified | Blocked | BTC/IRT is unsupported by current providers; numeric `Decimal` parameters have no typed JSON transport. Timeframe `1h` is supported. | Stop if instrument/provider/currency or parameter typing is unsupported or ambiguous. |
| 6 | Dataset source, identity, authorization verified | Not verified | No market data was accessed, decoded, inspected, or consumed in Stage 3L. | Stop if dataset source/fingerprint/authorization cannot be proven. |
| 7 | Dataset period/boundaries verified | Not verified | Boundary policy identified; no data was read. Owner must confirm the requested window lies inside `[2021-01-01T00:00:00Z, 2024-07-01T00:00:00Z)` and excludes reserved `[2024-07-01T00:00:00Z, 2026-09-01T00:00:00Z)`. | Stop on any boundary ambiguity or reserved-range overlap. |
| 8 | Costs and accounting assumptions reviewed | Not verified | Cost fields and accounting model exist; no BTC/IRT cost or currency review was performed. | Stop if costs are placeholders treated as measured facts. |
| 9 | Warm-up and sample-size considerations documented | Not verified | Feasibility matrix records `lookback + 1` warm-up and the absence of automatic warm-up exclusion; no sufficiency criterion was approved. | Stop if sample-size criteria are missing or presented as approved proof thresholds. |
| 10 | Provenance/reproducibility checks planned | Verified for capability | Manifest, dataset/strategy identity, report digest, reconciliation, and verification paths are covered by existing code/tests; binding traceability was added and tested. No run was performed. | Stop if a future run cannot be tied to an immutable manifest/provenance. |
| 11 | Database/migration readiness verified | Partially verified | Alembic code head is `20261201_0011`; migration upgrade/downgrade/history-preservation tests pass on SQLite. Intended development PostgreSQL was unavailable and runtime `alembic current` remained unverifiable. | Stop if DB unavailable, migration head unknown/mismatched, or environment may touch production. |
| 12 | Authorization requirements satisfied | Requires owner action | Obtain explicit written approval for the specific experiment definition; confirm validation/OOS/Gate 2/Gate 5 remain not authorized. | Stop without explicit owner authorization. |
| 13 | Development/validation/OOS separation confirmed | Requires owner action | Stage 3L added no validation/OOS path and left the deny-by-default gate unchanged. Owner must still confirm separation for any future proposal. | Stop if any split/gate is ambiguous. |
| 14 | Required owner approvals recorded | Requires owner action | Record approver, date, approved hypothesis version, approved experiment definition, approved data source/costs. | Stop if approvals are incomplete. |
| 15 | Failure handling / stop conditions acknowledged | Requires owner action | Define what happens on data mismatch, reconciliation failure, provenance failure, unexpected costs, or insufficient sample. | Stop and record incident; do not rerun with altered assumptions without new version. |

## Status legend

- **Verified** — evidence captured in Stage 3L repository checks.
- **Partially verified** — capability/code evidence captured; runtime or end-to-end evidence still missing.
- **Not verified** — not yet checked; no data was accessed.
- **Requires owner action** — cannot be completed by the agent.
- **Blocked** — cannot be completed due to a known incompatibility/environment/authorization condition.
- **Not applicable** — justified in evidence.
