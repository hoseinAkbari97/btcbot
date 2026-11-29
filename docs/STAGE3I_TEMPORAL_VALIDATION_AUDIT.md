# Stage 3I temporal-validation reconnaissance audit

Baseline: `f5ad8de` on `main`, clean worktree, `HEAD == origin/main`.
This audit was read-only. It changes no authorization, gate, threshold, access
restriction, historical result, or dataset.

## 1. Current temporal data capabilities

- Candles are uniquely keyed by instrument, source, timeframe and `open_time`
  (`backend/app/models/market_data.py:60-83`). `list_candles()` applies
  `[start, end)` and deterministic ordering, then applies a `limit` after a
  descending sort and reverses the result
  (`backend/app/repositories/market_data.py:140-174`).
- Stage 3H added source-aware keyset batches and a streaming dataset fingerprint
  over the exact candles consumed by a run
  (`backend/app/repositories/market_data.py:176-225`,
  `backend/app/services/provenance/dataset.py:21-155`).
- The runner accepts a requested period and `max_candles`, records actual
  first/last candle times, and writes an immutable manifest for each new run
  (`backend/app/services/backtest/runner.py:100-213`,
  `backend/app/services/experiment/service.py:337-533`).
- Evaluation allows only `RunMode.RESEARCH`; monthly segments are in-sample and
  explicitly not out-of-sample
  (`backend/app/services/evaluation/config.py:93-97`,
  `backend/app/services/evaluation/robustness.py:191,230-232`).
- There are no backend temporal partition, split, fold, embargo, purge,
  walk-forward, or OOS state fields in experiment/run/report models.

## 2. Existing data-access restrictions

- `EvaluationConfig.allowed_modes` defaults to `("research",)`, and
  `verify_run()` rejects unknown or non-research modes with the explicit
  message that reserved or holdout data needs separate authorization
  (`backend/app/services/evaluation/config.py:93-97`,
  `backend/app/services/evaluation/provenance.py:192-204`).
- Experiment submissions hard-code `mode: Literal["research"]`, and
  orchestration uses `RunMode.RESEARCH`
  (`backend/app/schemas/experiment.py:63`,
  `backend/app/services/experiment/service.py:459`).
- Routes use only a DB session dependency; no user/role authorization layer was
  found in the inspected experiment/backtest/verification routes
  (`backend/app/api/routes/experiment.py:58-60`,
  `backend/app/api/routes/backtest.py:152-156`).
- Governance forbids validation/OOS access without a new, explicit, dated owner
  authorization (`docs/research/stage2zd/STAGE2ZD_AUTHORIZATION_BOUNDARY.md:98-109`,
  `docs/research/stage2zq/STAGE2ZQ_AUDITOR_SOURCING_AND_GOVERNANCE_REMEDIATION.md:482-499`).
  No code path or endpoint overrides that prohibition.

## 3. Existing research authorization state

- The only fixed and authorized research block is the Gate 1 development
  interval `[2021-01-01T00:00:00Z, 2024-07-01T00:00:00Z)`, and that authorization
  is limited to the Gate 1 research leg
  (`docs/research/stage2zc/STAGE2ZC_O2_OWNER_AUTHORIZATION_RECORD.md:98-107,122-137`).
- The remainder `[2024-07-01T00:00:00Z, 2026-09-01T00:00:00Z)` is reserved and
  was not decoded. Validation and OOS subranges are not fixed; the familiar
  engineering split is explicitly non-governing
  (`docs/research/stage2zc/STAGE2ZC_DEVELOPMENT_VALIDATION_OOS_RANGE_AND_HASH_RECORD.md:15-43,81-110`).
- Gate 2, Gate 5 validation/OOS performance, and validation/OOS access of any
  kind remain **NOT AUTHORIZED**
  (`docs/research/stage2zd/STAGE2ZD_AUTHORIZATION_BOUNDARY.md:53-70`,
  `docs/research/stage2zk/STAGE2ZK_OWNER_DECISION_RECORD.md:200-207`,
  `docs/research/stage2zq/STAGE2ZQ_AUDITOR_SOURCING_AND_GOVERNANCE_REMEDIATION.md:484-497`).
- No validation, OOS, Gate 5, or Stage 3I authorization ID exists. A separate
  explicit owner act is the only mechanism capable of creating one; this stage
  does not create or simulate it.

## 4. Potential leakage paths

- `list_candles()` applies `limit` to the newest rows in the requested range, so
  `max_candles` can silently truncate early history and shift the effective
  start later than the requested partition start.
- Requested period, warm-up context, actual evaluated candle span, and engine
  first/last times are separate facts; confirming a manifest hash does not prove
  that the intended temporal partition was evaluated.
- The engine processes every supplied candle and force-closes open positions at
  the final close, so warm-up PnL and boundary-spanning trades can enter reported
  performance unless explicitly excluded or flagged.
- Strategies may declare `warmup_bars`, features and events; a future provider
  containing post-bar information would be a leakage surface.
- Default selection can mix sources; a plan that does not pin `source_ids` can
  evaluate a different dataset identity than the one it validated.
- Stage 3H verification proves recorded input/output integrity only. It cannot
  make an unauthorized or mis-windowed partition authorized or valid.

## 5. Minimum implementation needed

Build plan-only and read-mostly infrastructure that cannot execute reserved
partitions:

1. An immutable, fingerprinted validation plan with ordered half-open
   partitions (`[start, end)`), explicit roles, source identity, dataset
   fingerprint, frozen strategy/config/cost assumptions, and version fields.
2. Pure partition and walk-forward builders that enforce chronological order,
   no overlaps, exact step size, expanding/rolling windows, and explicit
   purge/embargo intervals with recorded reasons.
3. An authorization interface whose default is `unavailable`; OOS execution
   remains blocked unless an existing valid authorization is supplied, and this
   stage supplies none.
4. Strict partition-bound checking against recorded dataset identity and
   source IDs before any run is linked to a fold; no implied warm-up PnL.
5. Per-fold provenance links and transparent aggregation that reports failed,
   unavailable and unverified folds instead of hiding dispersion.
6. A narrow API and dashboard section that can show plans, partitions and
   statuses, while making clear that no validation or OOS execution occurred.

This audit is the only Stage 3I change at this point. No authorization status
or access restriction was changed.
