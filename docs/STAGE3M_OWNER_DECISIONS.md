# Stage 3M owner decisions

**Status: all decisions are OPEN. This document records the questions the owner must answer. It does not select a market, timeframe, dataset, strategy, parameter representation, cost basis, or database environment. It does not authorize an experiment.**

Supporting evidence: `docs/STAGE3M_RESEARCH_PATH_COMPARISON.md` and `docs/STAGE3M_STRATEGY_AND_PARAMETER_COMPATIBILITY.md`.

## Required decisions

| # | Decision required | Current state | Evidence / implication | Owner answer |
| ---: | --- | --- | --- | --- |
| 1 | Market / instrument | **OPEN** | Choose BTCUSDT or BTC/IRT. BTC/IRT is unsupported by current providers; BTCUSDT is supported but is a different market and must not be treated as an approved substitution for BTC/IRT. | |
| 2 | Timeframe | **OPEN** | `1h` is supported and the proposal uses it. Any other timeframe must be explicitly selected; no selection is made here. | |
| 3 | Existing development data vs new data-source implementation | **OPEN** | Existing BTCUSDT files are present but ignored by git and span the reserved tail; no BTCIRT dataset exists. Owner must choose bounded existing data or commission a new source. | |
| 4 | Strategy selection or approval to implement a proposed strategy | **OPEN** | `donchian_breakout` exists, is registered, and matches the proposed defaults. It is a scientific control, not a validated edge. Owner may select it, select another registered strategy, or request implementation separately. | |
| 5 | Decimal parameter representation | **OPEN** | Proposed design: canonical decimal strings for declared `Decimal` fields, validated before freeze and converted to `Decimal` only at construction. No coercion to binary floats. Not implemented in Stage 3M. | |
| 6 | Cost assumptions requiring owner review | **OPEN** | Current defaults: fee `0.001`, spread `0.0002`, slippage `0.0001`, latency `1` bar, `cost_scale=1`. The `26 bp` figure is a labelled Binance proxy, not a measured Nobitex cost. Published IRT maker/taker documentation exists but is not implementation or measured execution evidence. Owner must approve the exact assumptions and their currency/venue meaning. | |
| 7 | Development PostgreSQL availability and timing | **OPEN** | Local `127.0.0.1:5432` was unavailable; Docker Compose uses host `postgres` with development credentials; application/Alembic defaults use `localhost:5432`. No tracked production DB configuration was found. Safe owner action: make a clearly non-production DB available, then allow read-only revision verification (`alembic current`). No service start, migration, reset, seed, or production connection was performed here. | |
| 8 | Explicit confirmation that no experiment has been authorized | **OPEN** | Stage 3K/3L/3M all state the proposal is NOT AUTHORIZED and NOT EXECUTED. Gate 2, Gate 5, validation/OOS, paper/live trading, and order submission remain outside scope. Owner must state this confirmation explicitly in the decision record. | |

## Supporting notes

- The authorized development block recorded in prior governance documents is `[2021-01-01T00:00:00Z, 2024-07-01T00:00:00Z)`; the reserved interval `[2024-07-01T00:00:00Z, 2026-09-01T00:00:00Z)` remains unavailable without separate authorization.
- The known BTCUSDT dataset file contains data through 2026-08-31; its full span is not authorized for research use. A bounded development-only read path must be approved before any future run.
- Stage 3L hypothesis binding is traceability only. It does not approve a hypothesis, authorize an experiment, or change any governance rule.
- No optimization, parameter search, automated discovery, or ML-based selection is proposed or approved.
- No market-data provider, ingestion path, strategy, transport code, migration, or database record was changed in Stage 3M.

## Decision recording template

Owner answers should be recorded verbatim with date, approver identity, and exact values:

```text
Owner:
Date (UTC):
Decision 1 (market/instrument):
Decision 2 (timeframe):
Decision 3 (existing data vs new source):
Decision 4 (strategy):
Decision 5 (decimal representation):
Decision 6 (cost assumptions):
Decision 7 (development DB availability/timing):
Decision 8 (explicit no-experiment-authorization confirmation):
Notes / constraints:
```

**Until all eight decisions are recorded, Stage 3M remains a decision package only. No further execution step is authorized by this document.**
