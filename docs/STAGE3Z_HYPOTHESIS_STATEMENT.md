# Stage 3Z — Hypothesis Statement Verification

## Proposed hypothesis (unchanged from Stage 3X)

> A fixed Donchian breakout strategy on BTCUSDT hourly candles, using a 20-bar
> entry lookback, 10-bar exit lookback, 2% stop fraction, 2x target multiple,
> and 1% risk fraction, produces positive net R after the project's frozen
> transaction-cost assumptions over the proposed development interval.

### What it asserts

- The strategy's mean net R per closed trade after all configured costs is
  positive over the proposed development interval.

### What it does not assert

- It does not assert that the strategy is profitable in the future.
- It does not assert that the strategy is profitable in any other market or
  timeframe.
- It does not assert that the strategy is robust or generalizable.
- It does not claim any causal mechanism for profitability.

### Null hypothesis

Mean net R <= 0 after costs.

### Primary metric

Mean net R per closed trade after all configured costs.

### Falsification conditions

The hypothesis is contradicted if:

1. Mean net R <= 0.
2. Break-even cost multiplier <= 1.0.
3. Trade count below the approved interpretability floor (proposed 30).
4. Reconciliation failure.
5. Provenance failure.

### Market

BTCUSDT (substitution from BTC/IRT, not yet approved).

### Versioning

`POST /api/v1/hypotheses` creates an immutable version 1 with a stable
`hy_<fingerprint[:32]>` ID. Revisions append new versions. The experiment
binds to an exact `hypothesis_id` + `hypothesis_version` +
`hypothesis_definition_fingerprint`.

Status: PROPOSED — NOT APPROVED (pending owner decision A).
