# Stage 3N — Experiment Preflight

## 1. Exact Hypothesis Version

| Field | Value |
| --- | --- |
| **Hypothesis ID** | Not yet bound (Stage 3L binding not applied) |
| **Hypothesis version** | Not yet bound |
| **Hypothesis text** | H1 (proposed, not approved): For BTC/IRT on `1h` candles, entering long on a breakout above the prior 20-bar Donchian high and exiting by the existing strategy exit rule produces mean net `R` > 0 after configured fee/spread/slippage/latency costs over the proposed development sample, with enough closed trades to be interpretable. |
| **Status** | PROPOSED ONLY — NOT AUTHORIZED — NOT EXECUTED |

## 2. Exact Strategy Source Identity

| Field | Value |
| --- | --- |
| **Strategy name** | `donchian_breakout` |
| **Strategy source SHA-256** | `263be88a648b8bee1a9ff6fb832ff4c22e0c790ec98db4e30755800007df042c` (HEAD blob at reviewed revision) |
| **Strategy file** | `backend/app/services/backtest/baselines.py` |
| **Registered name** | `donchian_breakout` in default registry |
| **Strategy version** | `"1"` (fallback; registry declares no `StrategyCapabilities`) |
| **Code identity** | `strategy_identity()` can capture source SHA at run time; no run-time manifest exists (Stage 3M did not invoke a run) |
| **Nature of strategy** | Scientific baseline/control, not a validated edge |

### Strategy Semantics (verified by code inspection)

- **Entry**: Long when `candle.close > max(previous lookback highs)`; channel excludes the current bar
- **Parameters**: `lookback=20`, `exit_lookback=10`, `stop_fraction=Decimal("0.02")`, `target_multiple=Decimal("2")`, `risk_fraction=Decimal("0.01")`
- **Exit**: Close below the previous `exit_lookback` low emits `CLOSE`; protective stop/target barriers also handled by the engine
- **Stop**: `stop = candle.low * (1 - stop_fraction)` at the entry signal bar
- **Target**: `target = candle.close + (candle.close - stop) * target_multiple` when risk per unit is positive
- **Warm-up**: Strategy returns `HOLD` until `len(history) >= lookback + 1`
- **Shorting**: Strategy is long-only; engine supports shorts but proposal disables them

## 3. Exact Experiment Configuration

| Field | Value |
| --- | --- |
| **Strategy** | `donchian_breakout` |
| **lookback** | `20` |
| **exit_lookback** | `10` |
| **stop_fraction** | `"0.02"` (canonical string; not yet coerced to `Decimal` at construction) |
| **target_multiple** | `"2"` (canonical string) |
| **risk_fraction** | `"0.01"` (canonical string) |
| **configuration_fingerprint** | Not yet computed (depends on decimal transport resolution) |
| **idempotency_key** | Not yet computed |
| **mode** | `research` (default; no validation/OOS) |
| **hypothesis_id** | null (not bound) |
| **hypothesis_version** | null (not bound) |

### Decimal Parameter Representation (Stage 3M design — not yet implemented)

- **Current path**: `ExperimentSubmission.parameters` is `dict[str, Any]`; JSON numbers become `int`/`float`; JSON strings remain `str`; no coercion to `Decimal` before strategy construction
- **Problem**: `0.02` arrives as binary `float`; `"0.02"` arrives as `str`; strategy's `Decimal` arithmetic receives non-`Decimal` values
- **Proposed design** (Stage 3M, not implemented): canonical decimal strings (`"0.02"`, `"2"`, `"0.01"`) stored unchanged in frozen configuration; validated before freeze; converted to `Decimal` only at strategy construction boundary
- **Fingerprint stability**: Canonical strings would make `configuration_fingerprint` deterministic across JSON transports
- **Backward compatibility**: Historical rows with numeric values remain untouched and readable; no backfill or reinterpretation

## 4. Dataset Fingerprint and Interval

| Field | Value |
| --- | --- |
| **Dataset** | `BTCUSDT-1h-20210101-20260901.json` (full file span 2021-01-01 to 2026-08-31) |
| **Selected interval** | `[2021-01-01T00:00:00Z, 2024-01-01T00:00:00Z)` |
| **Manifest fingerprint** | SHA-256 `52e9ce9b8924bbcb9ed9c69a25017ec5547f7dce6dc79fd70657d9cc7ea8fe69` (1h entry in `backend/data/datasets/manifest.json`) |
| **Authorized development interval** | `[2021-01-01T00:00:00Z, 2024-07-01T00:00:00Z)` |
| **Reserved interval** | `[2024-07-01T00:00:00Z, 2026-09-01T00:00:00Z)` — selected interval does not intersect |
| **Gap analysis** | 7 gaps, 14 missing bars across full span; gap locations within selected interval not verified (would require restricted data scan) |
| **Identity verification** | Fingerprint computed from manifest metadata only; full-candle-file scan not performed |

## 5. Accounting and Cost Assumptions

| Cost component | Assumption | Status |
| --- | --- | --- |
| **Initial capital** | `100,000,000` (project-standard research capital) | Proposed design choice |
| **Position sizing** | Risk/allocation behavior as implemented by strategy+engine; recorded in trade ledger | Existing capability |
| **risk_fraction** | `0.01` | Proposed/default; meaning depends on stop distance and engine sizing path |
| **Fee** | Project default/configured research assumption; must be recorded in run config | Proposed; not a measured Nobitex fact |
| **Spread** | Project default/configured research assumption; must be recorded | Proposed |
| **Slippage** | Project default/configured research assumption; must be recorded | Proposed |
| **Latency** | Project default/configured assumption; must be recorded | Proposed (1 bar) |
| **Fixed bps assumption** | `26 bp` remains a frozen project assumption where referenced, not owner-derived/measured Nobitex cost | Existing governance constraint |
| **cost_scale** | `1` | Existing default |

**Important**: `risk_fraction = 0.01` does NOT automatically mean 1% of equity is at risk unless the engine's implementation supports that interpretation. The meaning depends on stop distance and engine sizing path (see Stage 3M review).

## 6. Warm-up and Sample-Size Considerations

| Item | Value | Notes |
| --- | --- | --- |
| **Warm-up requirement** | Strategy requires `len(history) >= lookback + 1` (i.e., >= 21 bars) before first evaluated signal | Warm-up bars must be explicitly documented; not automatically excluded in simple development backtest path |
| **Minimum closed trades** | >= 30 (proposed interpretability floor; not an approved sufficiency threshold) | Below 30, outcome is `insufficient_evidence` |
| **Development sample period** | `[2021-01-01T00:00:00Z, 2024-01-01T00:00:00Z)` | ~3 years 1 month of 1h candles |
| **Warm-up bars exclusion** | Not automatic | Proposal must explicitly account for warm-up bars before evaluated window |
| **Sample size sufficiency** | unverified without executing backtest | Per metadata only; no candle-level verification |

## 7. Unsupported or Uncertain Assumptions

The following are explicitly **not authorized** and remain as open owner decisions:

- **Instrument**: BTC/IRT proposed in Stage 3K; BTCUSDT is the available market. BTCUSDT must not be silently substituted for BTC/IRT.
- **Decimal parameter transport**: Canonical string design proposed in Stage 3M but not implemented; no JSON-to-`Decimal` coercion exists at strategy boundary.
- **Runtime DB/provenance verification**: Local PostgreSQL unavailable; `alembic current` cannot connect to `127.0.0.1:5432`.
- **Cost assumptions measured at venue**: All cost values (fee, spread, slippage, latency) are frozen project assumptions, not measured Nobitex execution evidence.
- **BTC/IRT accounting currency**: Current defaults are BTCUSDT/USDT; IRT-specific model not implemented.
- **Warm-up bar handling**: No automatic warm-up exclusion in the simple development backtest path.
- **Minimum trade count interpretability**: >= 30 is a proposed floor, not an approved threshold.
- **Hypothesis binding**: Not yet applied; Stage 3L binding not invoked.

*All assumptions above are proposed design choices requiring explicit owner approval. No experiment execution has occurred.*