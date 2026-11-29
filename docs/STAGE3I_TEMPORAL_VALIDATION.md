# Stage 3I temporal validation framework

This stage adds immutable research plans, partition-scoped execution, bounded
walk-forward folds, transparent aggregation, and minimal inspection surfaces.
It adds **no authorization**, **no validation/OOS range**, and **no trading**.
Only the already-authorized Gate 1 development block may be read; see
`STAGE3I_TEMPORAL_VALIDATION_AUDIT.md` for the governing boundary.

## Frozen design

- Every evaluated window is half-open UTC `[start, end)`. Optional
  `context_start` supplies warm-up candles only and is never evaluated.
- `ValidationPlanDefinition` captures symbol, timeframe, dataset fingerprint,
  pinned source IDs, ordered partitions, frozen strategy identity/version/
  parameters/config, backtest costs, accounting/engine/evaluation versions, and
  timestamps. `plan_fingerprint` deliberately excludes mutable lifecycle
  fields, so authorization/execution updates cannot change the design identity.
- `WalkForwardConfig` builds ordered expanding or rolling folds with purge,
  embargo, warm-up exclusion, and `max_folds <= 200`. It never optimizes or
  selects a strategy. Folds are rejected if any window leaves the plan's frozen
  partitions.

## Execution and leakage control

- `ValidationService` uses a deny-by-default `AuthorizationGate`. With no
  injected production provider, every partition is `not_authorized`; folds are
  still created and visibly marked without reading a candle.
- `load_partition_selection()` streams only the assigned window plus declared
  context, enforces source pinning, chronological order, duplicates, warm-up
  sufficiency, candle-count limits, and Stage 3H dataset fingerprint identity.
- `validate_trade_boundaries()` fails a fold if any trade signal, entry, or exit
  falls outside the evaluated half-open window, including an end-of-data
  liquidation that would use a future candle.
- An executed fold reuses the existing backtest engine, writes a Stage 3H run
  manifest, and links an evaluation report. Verification means integrity only;
  it is not strategy validity, profitability, or future-performance evidence.

## States

`plan_created`, `development_execution_completed`,
`validation_execution_completed`, `oos_authorized`, `oos_execution_completed`,
and `oos_result_verified` are distinct. OOS authorization requires an existing
governance record from an injected provider; no endpoint accepts an
authorization record or grants access. `authorize_oos` and `verify_oos` refuse
to advance state when no valid record or no verified OOS execution exists.

## Aggregation

- Per-fold net return, trades, max drawdown, expectancy, profit factor, cost
  break-even, evidence level, and warnings are exposed individually.
- Min/median/max and range dispersion are reported for available folds only.
- Failed, unavailable, and unverified folds remain visible and block pooling.
- No average ratio, single robustness score, or pooled inference is produced.

## Inspection surfaces

- API: `/api/v1/validation/plans`, `/plans/{id}`, `/plans/{id}/aggregation`,
  `/plans/{id}/folds`, `/plans/{id}/partitions`,
  `/plans/{id}/oos/authorize`, `/plans/{id}/oos/verify`, and
  `/folds/{id}/execute`. Fold details include `execution_permitted`, computed
  from the same deny-by-default gate; the UI offers execute only for permitted
  folds.
- Frontend: `/validation` lists plans and shows frozen partitions, fold state,
  provenance/verification, warnings, blockers, aggregation, and limitations.

## Explicit non-goals

No live or paper trading, no restricted data access, no unauthorized OOS run,
no historical report rewrite, no lifecycle backfill, no threshold/gate change,
and no profitability or robustness claim.
