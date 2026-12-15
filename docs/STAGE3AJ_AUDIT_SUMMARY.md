# Stage 3AJ — Audit Summary (Cost-Feasibility Gate & Pre-Registration)

**Status:** COMPLETE (specification/research only; no implementation)  
**Date:** 2026-12-15  
**Branch:** `main`

## What was done

1. **Committed and pushed** the existing untracked Stage 3AJ preregistration JSON as `74a6ce2` (`docs(research): add stage 3AJ preregistration spec`) so the worktree started from a clean committed baseline for the requested deliverables.
2. **Re-derived the cost hurdle** from the Stage 3AH/3AI evidence and the Nobitex fee schedule documented in the repo (Stage 2ZC, retrieved 2026-11-14). Did not trust the old 6 bp concession.
3. **Inspected actual available data** (file-level, no DB mutation): BTCUSDT 1h/4h/5m/15m JSON datasets and `backend/data/datasets/manifest.json`. Confirmed 4h file is complete (12,414 bars, 0 gaps, 0 dupes) covering 2021-01-01T00:00:00Z..2026-08-31T20:00:00Z. Confirmed the historical DB source covers only up to 2024-06-30 and the 4h is not ingested.
4. **Confirmed 2024 H1 is not reusable** as test. Reserved 2024-01-01..2024-07-01 as quarantine and selected 2024-07-01..2026-09-01 as the single untouched test period (4,752 4h bars, 26 months).
5. **Froze exactly one candidate**: `btcusdt_4h_donchian_55_20_trend_v1` (BTCUSDT 4h, long-only spot, Donchian 55-bar breakout entry, 20-bar Donchian exit, 2*ATR(20) hard stop, 1% risk, 50% exposure cap, 1 position, no target, no pyramiding, next-open fills, 1-bar latency).
6. **Wrote the minimum-edge gate** and evaluation protocol. Added automated validation tests for the machine-readable spec.

## Key decisions (and why)

### Cost gate
- **Primary market is BTCUSDT (taker 13 bp/side, documented).** BTCIRT (25 bp/side) is a stress scenario only because the candidate is specified on BTCUSDT; mixing them would be a market/order-type error.
- **Hard gross-edge floor = 96 bp/round trip = conservative all-in round-trip cost.** This is the conservative scenario (13+15+15+5 bp per side = 48 bp; 96 bp RT), not an arbitrary multiplier. It equals base (50 bp) plus the full 46 bp base-to-conservative uncertainty gap for unmeasured spread/slippage/impact.
- **Statistical floor = lower 95% CI >= 50 bp/RT (base cost).** Point estimate must clear conservative cost; confidence bound must clear base cost. This handles both cost uncertainty and sampling uncertainty.
- **INCONCLUSIVE is a first-class outcome.** <15 test trades, dependence-method disagreement, or unresolved audit/data issues cannot be promoted.

### Data / test integrity
- **2024 H1 quarantined** because Stage 3AH used it as the test split.
- **Test period = 2024-07-01..2026-09-01** (26 months, 4,752 bars) — exists in the 4h file, never used by Stage 3AH/3AI.
- **No test-period performance was computed.** Dev+val-only data characteristics (ATR%, absolute moves, annualized vol) were computed to sanity-check plausibility; they are unconditional data properties, not strategy P&L, and did not select parameters. This is disclosed.
- **The 4h file is used as-is** (supplied, complete, no gaps). The 1h file has 14 missing hours in 7 known gaps; aggregating 1h->4h reproduces 4h OHLC except one 0.01 open-price rounding difference at 2023-03-24T12:00:00Z (a known 1h gap boundary). No data was repaired.

### Candidate selection
- **One rule only:** slow Donchian trend-following (55/20), the Stage 3AI R2 direction, using the canonical Turtle-system parameterization as a convention (not optimized).
- **No fixed take-profit.** Stage 3AI showed the 2R target was above average favorable excursion and truncated/gave back edge.
- **Long-only spot, 1 position, 1% risk, 50% cap, 2*ATR stop** — consistent with existing risk discipline; no leverage/futures/shorting.
- **Honest weakness:** this is a conventional rule with no project-specific empirical edge. It may fail; the protocol makes failure publishable.

## What was NOT done (by design)

- No strategy implementation or registration.
- No parameter optimization/search/grid/ML/GA.
- No backtest run for the candidate.
- No changes to existing strategies, DEMO bots, positions, orders, or portfolios.
- No DB migration, no dataset deletion/edit, no Docker build.

## Tests / validation

- Added `backend/tests/test_stage3aj_preregistration.py` to validate the frozen JSON spec, gate values, data policy, single-candidate constraints, and doc presence.
- Tests are static/spec-validation only (no DB, no runtime).

## Unresolved limitations / risks

- **Nobitex execution is unmeasured.** Fee schedule is current-documented; historical tier, spread, depth, slippage, outage, and fill behavior are unknown. BTCUSDT Binance data is a proxy.
- **6 bp historical concession was not calibrated.** Gate uses wider scenarios, but real BTCIRT friction could be worse than even the BTCIRT stress case.
- **4h OHLC path uncertainty.** Stop-gap handling is conservative but intrabar sequence is unknown.
- **Power is limited.** ~26 test round trips can detect only large effects (~0.5R-0.75R net). Small real edges may be INCONCLUSIVE.
- **Long-only spot is structurally exposed to bear regimes.** The rule can sit flat, but it cannot hedge; underperformance vs buy-and-hold in bull legs is possible.
- **No independent code audit yet** because no candidate code exists; audit is required before any test read.
- **DB does not contain 4h data.** Evaluation must load the immutable file (or a new non-destructive source) without editing existing sources.
- **Parameter provenance is conventional, not evidence-based.** 55/20/2*ATR is a canonical Turtle convention; this is disclosed to avoid false novelty, but it also means the choice is not derived from BTCUSDT Nobitex microstructure.

## Artifacts

- `docs/STAGE3AJ_COST_FEASIBILITY.md`
- `docs/STAGE3AJ_STRATEGY_PREREGISTRATION.md`
- `docs/STAGE3AJ_AUDIT_SUMMARY.md`
- `docs/research/stage3aj/stage3aj_preregistration.json`
- `backend/tests/test_stage3aj_preregistration.py`

## Final decision (direct answers)

1. **What gross edge must a future strategy demonstrate to overcome realistic costs?**  
   For BTCUSDT taker: **>= 96 bp gross expectancy per round trip** (point estimate, test period) as the hard economic floor (conservative all-in: 13 bp fee + 15 bp half-spread + 15 bp slippage + 5 bp impact per side = 48 bp/side, 96 bp RT). Additionally the **lower 95% CI must be >= 50 bp/RT** (base cost). Net expectancy must be > 0 with lower 95% CI > 0 at base cost, and net return must be > 0 at both base and conservative cost. At the planning point (12 RT/year, 30% avg notional) this is 1.80%/year base and 3.46%/year conservative break-even gross return; at 1h-like turnover it becomes prohibitive.

2. **Is the proposed higher-timeframe trend hypothesis economically plausible?**  
   **Plausible but unproven.** Plausible because dev+val unconditional 55-bar absolute moves have median 5.22% (p75 10.62%), which is large relative to the 0.96% conservative RT hurdle, and planned turnover (~12 RT/year) keeps annual cost drag to ~1.8–3.46% of equity. Unproven because no candidate backtest has been run, no Nobitex execution data is measured, and long-only spot can fail in chop/bear regimes.

3. **What exact strategy rule has been pre-registered?**  
   `btcusdt_4h_donchian_55_20_trend_v1` (v1.0.0): BTCUSDT 4h, long-only spot, 1 position. Enter long at next 4h open when close > max(high of prior 55 completed bars) and ATR20>0. Exit at next 4h open when close < min(low of prior 20 completed bars). Hard stop = entry_fill - 2*ATR20(signal bar), fixed, gap-through fills at open. No take-profit, no time exit. Risk 1% equity, size = risk/stop_distance capped by 50% exposure and cash, 1-bar latency, market/taker, full-fill model. Parameters: 55/20/20/2.0 ATR / 1% risk / 50% exposure.

4. **Is there sufficient untouched data to evaluate it honestly?**  
   **Yes, with caveats.** The 4h dataset contains an untouched test period 2024-07-01T00:00:00Z..2026-09-01T00:00:00Z (4,752 bars, 26 months, 0 gaps) that was never used by Stage 3AH/3AI (they used 2024 H1). Caveats: it is Binance BTCUSDT proxy data (not Nobitex), power is moderate (~26 expected trades, detects large effects only), and the 4h series is not in the DB (must be loaded from the immutable file).

5. **What must happen before implementation is justified?**  
   Independent spec review; implement in isolated path (no production registration, no existing-strategy edits); pass no-lookahead/accounting/fill/fee/stop audit; confirm data hash/integrity; freeze implementation commit; run dev+val without rule changes; run test once; independent audit of results. Also obtain/confirm Nobitex BTCUSDT min-notional/lot/fee-tier details before any real execution.

6. **What would cause us to reject this research direction?**  
   Any of: gross expectancy lower 95% CI <= 50 bp/RT; net expectancy <= 0 at conservative cost; net return <= 0 at base cost; fails exposure-matched buy-and-hold; <15 test round trips (inconclusive/no evidence); one trade >50% gross wins; dependence methods disagree; positive only in one fold/regime; any lookahead/accounting/data/execution violation; or any post-validation rule/parameter change. Also reject/park the direction if Nobitex measured friction is materially above the conservative scenario or if the test is inconclusive and no larger untouched period exists.
