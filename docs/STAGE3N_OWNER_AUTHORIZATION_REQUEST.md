# Stage 3N — Owner Authorization Request

**STATUS: NOT AUTHORIZED — NOT EXECUTED**

This document prepares a precise authorization request for the owner's review. It does not authorize any operation. No experiment has been executed. No backtest has been run. No validation, OOS, Gate 2, or Gate 5 operation has occurred.

---

## 1. Exact Hypothesis ID/Version

- **Hypothesis ID**: Not yet bound (Stage 3L binding not applied; no experiment record created)
- **Hypothesis version**: Not yet bound
- **Hypothesis text**: H1 (proposed, not approved): For BTCUSDT on `1h` candles, entering long on a breakout above the prior 20-bar Donchian high and exiting by the existing strategy exit rule produces mean net `R` > 0 after configured fee/spread/slippage/latency costs over the proposed development sample, with enough closed trades to be interpretable.
- **Status**: PROPOSED ONLY — NOT AUTHORIZED — NOT EXECUTED

## 2. Exact Experiment Definition (Proposed Immutable Configuration)

| Field | Value |
| --- | --- |
| **Strategy** | `donchian_breakout` |
| **lookback** | `20` |
| **exit_lookback** | `10` |
| **stop_fraction** | `"0.02"` (canonical decimal string) |
| **target_multiple** | `"2"` (canonical decimal string) |
| **risk_fraction** | `"0.01"` (canonical decimal string) |
| **mode** | `research` (default; no validation/OOS) |
| **hypothesis_id** | null (not bound) |
| **hypothesis_version** | null (not bound) |
| **configuration_fingerprint** | Not yet computed |
| **idempotency_key** | Not yet computed |

## 3. Exact BTCUSDT Dataset and Authorized Interval

| Field | Value |
| --- | --- |
| **Dataset file** | `backend/data/datasets/BTCUSDT-1h-20210101-20260901.json` |
| **Timeframe** | `1h` |
| **Selected interval** | `[2021-01-01T00:00:00Z, 2024-01-01T00:00:00Z)` |
| **Authorized development interval** | `[2021-01-01T00:00:00Z, 2024-07-01T00:00:00Z)` |
| **Reserved interval** | `[2024-07-01T00:00:00Z, 2026-09-01T00:00:00Z)` |
| **Interval containment** | Selected interval fully contained within authorized development interval; no intersection with reserved interval |
| **Manifest SHA-256** | `52e9ce9b8924bbcb9ed9c69a25017ec5547f7dce6dc79fd70657d9cc7ea8fe69` |

## 4. Strategy Source Identity and Parameters

| Field | Value |
| --- | --- |
| **Strategy name** | `donchian_breakout` |
| **Source SHA-256** | `263be88a648b8bee1a9ff6fb832ff4c22e0c790ec98db4e30755800007df042c` |
| **Source file** | `backend/app/services/backtest/baselines.py` |
| **Strategy version** | `"1"` |
| **Entry** | Long when `candle.close > max(previous lookback highs)` |
| **Stop** | `stop = candle.low * (1 - stop_fraction)` |
| **Target** | `target = candle.close + (candle.close - stop) * target_multiple` |
| **Exit** | Close below previous `exit_lookback` low; protective stop/target barriers also handled |
| **Warm-up** | `len(history) >= lookback + 1` (>= 21 bars) |
| **Shorting** | Disabled (long-only) |

## 5. Cost and Accounting Assumptions

| Cost component | Value | Label |
| --- | --- | --- |
| **Initial capital** | `100,000,000` | Proposed design choice |
| **risk_fraction** | `0.01` | Proposed/default |
| **Fee** | Project default (must be recorded in run config) | Proposed; not measured |
| **Spread** | Project default (must be recorded) | Proposed; not measured |
| **Slippage** | Project default (must be recorded) | Proposed; not measured |
| **Latency** | 1 bar | Proposed; not measured |
| **Fixed bps assumption** | 26 bp | Frozen project assumption |
| **cost_scale** | `1` | Existing default |

**Note**: All cost values are frozen project assumptions, not measured venue execution costs. `risk_fraction = 0.01` does NOT automatically mean 1% of equity is at risk unless the engine's implementation supports that interpretation.

## 6. Exact Operation Requested

**Requested operation**: Create and execute a single fixed-parameter development-range experiment on BTCUSDT 1h candles within the authorized interval `[2021-01-01T00:00:00Z, 2024-01-01T00:00:00Z)`, using the `donchian_breakout` strategy with the exact parameters listed above, under the project cost model, with provenance verification and reconciliation.

**What this operation would produce**:
- One run manifest with dataset fingerprint and strategy identity
- One experiment record with frozen configuration
- One evaluation report with reconciliation status
- No validation, OOS, Gate 2, or Gate 5 analysis

## 7. Operations Explicitly Excluded

The following are **NOT** requested and remain **NOT AUTHORIZED**:

- Temporal validation, walk-forward, or OOS execution
- Gate 2 or Gate 5 operations
- Reserved/restricted data access `[2024-07-01T00:00:00Z, 2026-09-01T00:00:00Z)`
- Paper trading, live trading, or exchange order execution
- Optimization, parameter search, automated discovery, or ML-based selection
- Any change to the proposed strategy parameters
- Any claim of profitability, edge, robustness, or validation
- Any modification to historical research records
- Any change to authorization gates or governance requirements

## 8. Known Risks and Limitations

1. **Decimal parameter transport unresolved**: Canonical string design proposed in Stage 3M but not implemented; no JSON-to-`Decimal` coercion exists at strategy boundary.
2. **Gap locations unverified**: 7 gaps and 14 missing bars across full 1h span; gap locations within the proposed interval cannot be verified without scanning restricted data.
3. **BTCUSDT ≠ BTC/IRT**: BTCUSDT is a different market from BTC/IRT; results do not transfer to Nobitex execution economics.
4. **Cost assumptions unmeasured**: All cost values are frozen project assumptions, not measured venue facts.
5. **Runtime DB unavailable**: Local PostgreSQL at `127.0.0.1:5432` is not available; provenance verification cannot be performed.
6. **Warm-up handling**: No automatic warm-up exclusion in the simple development backtest path; warm-up bars may enter reported performance.
7. **Hypothesis binding not applied**: Stage 3L binding not invoked; experiment would be unbound to hypothesis version.
8. **No minimum trade count guarantee**: >= 30 closed trades is a proposed floor, not an approved sufficiency threshold.

## 9. Remaining Owner Decisions

The following decisions must be made by the owner before authorization can be granted:

1. **Approve or reject BTCUSDT as the market** (vs. original BTC/IRT proposal; BTCUSDT is a different market, not an approved substitution)
2. **Approve the decimal parameter transport design** (canonical strings per Stage 3M, or alternative)
3. **Approve or modify cost assumptions** (fee, spread, slippage, latency, initial capital)
4. **Approve or modify the development interval** (`[2021-01-01T00:00:00Z, 2024-01-01T00:00:00Z)` vs. broader authorized range)
5. **Approve or modify the warm-up handling** (explicit warm-up exclusion vs. current engine behavior)
6. **Provide a development PostgreSQL instance** or authorize read-only revision verification
7. **Explicitly confirm** that no experiment has been authorized until all conditions are met

---

**NOT AUTHORIZED — NOT EXECUTED**

*This document is a preparation and preflight artifact. It does not authorize any operation. No experiment, backtest, validation, or OOS execution has occurred. No reserved data has been accessed.*