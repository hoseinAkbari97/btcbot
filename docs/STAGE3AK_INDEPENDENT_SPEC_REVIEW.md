# Stage 3AK — Independent Spec Review (btcusdt_4h_donchian_55_20_trend_v1)

**Status:** COMPLETE (spec review only; no implementation; no test-period evaluation)  
**Date:** 2026-12-15  
**Reviewer role:** independent audit of Stage 3AJ frozen spec (not the author)  
**Inputs:** `docs/STAGE3AJ_COST_FEASIBILITY.md`, `docs/STAGE3AJ_STRATEGY_PREREGISTRATION.md`, `docs/STAGE3AJ_AUDIT_SUMMARY.md`, `docs/research/stage3aj/stage3aj_preregistration.json`, `docs/STAGE3AI_INDEPENDENT_AUDIT.md`, immutable dataset `backend/data/datasets/BTCUSDT-4h-20210101-20260901.json`, backtest engine code (`engine.py`, `costs.py`, `outcome_contract.py`, `runner.py`).

## Evidence labels

- **[V] Verified** — checked against code/data/arithmetic in this repo.
- **[A] Assumption** — plausible but not measured/verified.
- **[R] Recommendation** — required action before implementation/test.

---

## 1) Economic hypothesis review

**Hypothesis (frozen):** 4h close above prior 55-bar high (9 days) signals multi-day BTCUSDT momentum; 20-bar (3.3 day) exit + no fixed target holds winners long enough to clear ~96 bp conservative RT friction at low turnover (8–15 RT/year).

### Assessment

| Question | Finding | Label |
|---|---|---|
| Why can a 55-bar breakout contain predictive information? | Time-series momentum/breakout continuation is a documented cross-asset mechanism (trend persistence, delayed diffusion, stop/attention clustering around visible highs). A 55-bar 4h high is a salient supply level; a close above it can indicate absorption. This is a mechanism, not evidence for this market/period. | [A] mechanism plausible; [V] no project evidence |
| Why 20-bar exit? | Conventional Turtle-style slower exit lets winners run; asymmetry (slow in / faster out) is reasonable for trend capture. But 20 is a convention, not derived from BTCUSDT/Nobitex microstructure. | [A] |
| What economic behavior creates edge? | Possible: momentum autocorrelation over multi-day horizons, liquidity/stop cascades above range highs, underreaction. None measured here. | [A] |
| Why fail in sideways markets? | Breakouts trigger near range highs and mean-revert; repeated 1R stop losses + RT costs accumulate ("whipsaw tax"). With 96 bp RT cost and 1% risk sizing, a few false breaks materially damage equity. | [V] mechanical risk |
| False-breakout vulnerability? | High by construction: rule is pure price-level breakout with no volume/regime filter. The only filters are ATR>0 and one-position. | [V] from spec |
| Long-only in prolonged bear markets? | Can be flat (no entry while below 55-bar high) which limits damage versus buy-and-hold, but bear-market rallies can trigger breakouts that fail; no short hedge. Exposure-matched B&H benchmark is the right control. | [V] |
| Turnover 8–15 RT/year defensible? | As planning assumption only. 55-bar breakout on 4h is slow; 8–15 RT/year is plausible, but actual count is unknown and can differ by regime. Gate requires >=15 test trades / 26 months (marginal). | [A] |
| Holding duration compatible with execution assumptions? | 2–8 weeks is compatible with next-4h-open market execution; not latency-sensitive. Gap risk across 4h bars is real but acknowledged. | [A] |

### Verdict

**PASS (plausible, weakly supported).** The mechanism is economically coherent and directly addresses the Stage 3AI failure mode (turnover/cost dominance). It is **not** validated by any project-specific evidence and remains a single conventional rule. No parameter search/alternative is recommended.

---

## 2) Cost hurdle audit

### Arithmetic/terminology

| Check | Result | Label |
|---|---|---|
| Per-side components sum | 13+15+15+5 = 48 bp/side | [V] |
| Round trip | 48*2 = 96 bp | [V] |
| Base / optimistic | (13+5+5+2)*2=50 bp; (13+2+2+0)*2=34 bp | [V] |
| Half-spread treated as per execution leg | Spec names "half-spread" and applies per side; consistent with paying half-spread on entry and half-spread on exit. | [V] terminology; [A] magnitude |
| Spread double-counted with slippage? | They are separate line items (15+15 in conservative). Risk: in practice quoted slippage sometimes includes spread. The spec does **not** define whether slippage is "beyond spread" or "all-in execution slippage". | [A] ambiguity / possible mild double-count |
| Market impact double-counted? | Separate 5 bp line; small-notional (250-500 USDT) makes non-zero impact plausible but unmeasured. Could overlap with slippage. | [A] |
| Maker/taker distinction | Explicitly taker market; maker not modelled. Correct for market orders. | [V] |
| BTCUSDT vs BTCIRT | Explicitly separated; BTCUSDT primary (13 bp taker), BTCIRT stress only (25 bp). Correct. | [V] |
| 13 bp fee supported? | Stage 3AI cites Nobitex base-tier schedule retrieved 2026-11-14: BTCUSDT 0.10%/0.13% maker/taker. 13 bp = taker side. Current-schedule documented; historical 2021-2026 and account tier unknown. | [V] documented current; [A] historical/applicability |
| Conservative enough for market orders? | For liquid BTCUSDT, 96 bp RT is conservative relative to 34-50 bp plausible range. For thin books/outages/Nobitex basis, unknown. The old 6 bp concession was far too low; 96 bp is a material improvement. | [A] |

### Cost-model findings

1. **[A] Spread/slippage/impact overlap is not formally defined.** The model may be slightly conservative (double-count) or slightly optimistic (if real Nobitex spread exceeds 15 bp half-spread). Direction unknown.
2. **[A] No Nobitex BTCUSDT historical spread/depth data in repo.** All non-fee components are judgment.
3. **[V] Stop orders are modeled as taker with same concession** — appropriate/conservative.
4. **[V] No funding/borrow/tax/withdrawal modeled** — correct for spot; omission is minor relative to fee/spread uncertainty.
5. **[R] Before implementation, record the exact Nobitex fee page/source snapshot used (date, URL/hash) and confirm account tier; do not lower hurdle.**

### Verdict

**PASS WITH CONDITIONS.** Arithmetic is correct. Fee component is documented-but-current-only. Non-fee components are explicitly estimated/unknown (which is honest). The 96 bp conservative floor is defensible as a gate, but the overlap definition between spread/slippage/impact must be written into the implementation spec to avoid accidental double-counting or omission.

---

## 3) Specification ambiguity audit

| Area | Spec text / behavior | Verdict | Label |
|---|---|---|---|
| 55-bar upper channel | `max(high[t-55] .. high[t-1])`, current bar excluded | Unambiguous | [V] |
| 20-bar lower channel | `min(low[t-20] .. low[t-1])`, current bar excluded | Unambiguous | [V] |
| Equal-to-channel | `close[t] > upper_channel[t]` (strict) | Unambiguous (equal does NOT enter) | [V] |
| Signal timing | evaluated at close of bar t | Unambiguous | [V] |
| Incomplete candles | not explicitly stated; engine assumes closed bars | Minor gap | [R] require `is_closed == true` or dataset contract |
| Next-bar-open execution | buy/sell at open of t+1, latency 1 bar | Unambiguous | [V] |
| Open above breakout level | fills at next open regardless of level (market order) + adverse concession | Unambiguous | [V] |
| Exit signal | close < lower_channel at close t -> sell open t+1 | Unambiguous | [V] |
| Stop vs channel exit priority | Different mechanisms: stop is intrabar active condition; channel exit is close-signal -> next-open. If stop triggers intrabar, position is already closed before next open. If both would be possible on same bar, stop (intrabar) wins by execution timing. | Needs explicit statement | [R] |
| Same-bar stop+target ambiguity | N/A (no target). Engine/outcome contract resolves stop/target ties as loss, but candidate has no target. | Unambiguous | [V] |
| Gap below stop | if bar opens below stop, fill at open; else fill at stop | Unambiguous and conservative | [V] |
| End-of-data | liquidate at final close; count as trade | Unambiguous; matches engine | [V] |
| No same-bar re-entry | after exit, no re-entry on same bar | Unambiguous | [V] |
| ATR definition | `TR[t]=max(h-l, abs(h-prev_close), abs(l-prev_close))`; `ATR20=SMA(TR[t-19..t])`; no Wilder smoothing | Unambiguous | [V] |
| ATR=0 guard | entry requires ATR>0; sizing would divide by stop_distance | Unambiguous enough | [V] |

### Critical ambiguity: stop anchoring / sizing consistency

**[V] Inconsistency risk:** Spec states `stop = entry_fill_price - 2 * ATR20[signal_bar]` (fixed). Sizing states `stop_distance = 2 * ATR[20] at the signal bar` and `raw_notional = risk_amount * signal_close / stop_distance`. The stop distance (3.52% in median case) is the same magnitude, but sizing uses `signal_close` while stop is anchored to `entry_fill_price`. Because entry is next open plus adverse concession, actual risk = `size * (entry_fill - (entry_fill - 2*ATR)) = size * 2*ATR` (same dollar distance) but the *notional* was computed from `signal_close`. The difference is small (signal_close vs entry_fill) but real.

Also with a gap-up open, the position is entered higher while stop remains `entry_fill - 2*ATR` (fixed distance below fill) — this is fine and means actual risk in USD is `size*2*ATR`. The spec already says "actual risk reported; next-open gap can change it" which covers gap-through-stop cases. It should also explicitly state that sizing uses signal-bar close as reference price and stop is anchored to actual entry fill (or define both on the same reference).

**[R] Implementation spec must pin one formula:**
- `stop_distance_price = 2 * ATR20[signal_bar]` (price units, fixed at signal)
- `stop_price = entry_fill - stop_distance_price` (anchored to fill; fixed after)
- `size = floor_to_lot(min(risk_amount / stop_distance_price, max_notional / entry_fill, available_cash_after_fee / entry_fill))`
- Report both planned risk (signal) and realized risk (fill).

### Stop behavior (must be explicit)

- **Fixed after entry:** YES per spec. [V]
- **Never moves up/down:** YES. [V]
- **Not recalculated:** uses ATR20 at signal bar only. [V]
- **Gap through stop:** fill at open (worse), adverse concession applied. [V]
- **Stop execution modeled as market/taker:** YES. [V]
- **Stop slippage included:** yes, via cost concession on exit leg. [V]
- **No trailing stop:** explicitly forbidden. [V]

### Verdict

**PASS WITH CONDITIONS.** Core rules are mostly unambiguous. Two items need explicit implementation-contract text before coding: (a) stop/sizing reference-price consistency; (b) stop-vs-channel-exit precedence rule (intrabar stop first). Minor: closed-bar requirement.

---

## 4) Position sizing & risk consistency

### Arithmetic check (median ATR case: ATR20=1.76% of price, close=100, equity=1000)

| Step | Value | Label |
|---|---:|---|
| risk_amount = 1% * 1000 | 10 USDT | [V] |
| stop_distance = 2*1.76 = 3.52 | 3.52 price units | [V] |
| raw_notional = 10*100/3.52 | 284.09 USDT (28.4% equity) | [V] |
| cap = min(284.09, 500, cash) | 284.09 (cap not binding) | [V] |
| entry_fill = 100.25 (0.25% concession) | 100.25 | [V] example |
| size = 284.09/100.25 | 2.8338 | [V] |
| actual risk = size*(entry_fill-stop)=2.8338*3.52 | 9.975 USDT = 0.9975% | [V] |

### Binding-cap case (small ATR = 0.5%)

| Step | Value | Label |
|---|---:|---|
| raw_notional = 10*100/1.0 | 1000 USDT (100% equity) | [V] |
| capped at 50% exposure / cash | 500 USDT | [V] |
| actual risk = (500/100.25)*1.0 | 4.988 USDT = 0.499% | [V] |

**[V] Critical finding:** when ATR is small, the 50% exposure cap binds and **effective risk drops to ~0.5%** (or less), not 1%. The spec mentions "actual risk reported..." but still states "Risk fraction 1.00% of equity" as the parameter. This is the same class of label-vs-effective issue Stage 3AI found in 3AH.

**[R] The implementation must report both:** configured risk fraction (1%), sizing-limited actual risk at fill, and cap-binding indicator. The spec should be amended (versioned) to state "target risk 1%, effective risk <= 1% and reduced when exposure/cash cap binds."

### Other sizing checks

| Check | Result | Label |
|---|---|---|
| Available cash / entry fee affordability | Spec says `min(raw_notional, 0.50*equity, available_cash)` but does not subtract entry fee from cash before sizing. | [R] must include fee-aware cash |
| Stop distance = 0 / ATR = 0 | Entry requires ATR>0; good. | [V] |
| Lot-size rounding | Mentioned ("rounded down to venue lot size") but lot size unknown. | [A] |
| Minimum notional | 10 USDT placeholder; must be verified before implementation. | [A] |
| Quantity precision | not specified. | [R] |
| Price gaps between signal and execution | next-open can gap; stop anchoring to fill means stop distance in price is preserved, but slippage worsens entry. | [V] |
| Risk after execution costs | Fee is charged separately; stop P&L will be worse than 1R by exit costs. Net R on stop loss will be ~ -(1 + cost/ risk). | [V] |
| Max exposure never exceeded | cap enforces 50% at sizing; mark-to-market can drift slightly intrabar but next bar re-evaluates only on exit (single position). Acceptable if checked at entry. | [A] minor |

### Verdict

**PASS WITH CONDITIONS.** Formula is arithmetically coherent. The exposure-cap-binding/effective-risk issue must be made explicit (not silently inherited like Stage 3AH). Fee-aware sizing and lot/precision placeholders must be resolved before implementation.

---

## 5) Statistical power & acceptance criteria audit

### Sample reality

- Planning: 12 RT/year * 26 months = ~26 test trades. Dev+val ~36. 
- Gate minimum: 15 test, 25 dev+val.
- 26 trades is above minimum but small.

### What 26 trades can/cannot support

| Claim | With N=26 | Label |
|---|---|---|
| Detect 1.0R net edge (sigma=1.0R) | feasible (needs ~8) | [V] by planning table |
| Detect 0.75R net edge (sigma=1.0R) | feasible (needs ~14) | [V] |
| Detect 0.50R net edge (sigma=1.0R) | borderline (needs ~31) | [V] |
| Detect 0.50R net edge (sigma=1.5R) | underpowered (needs ~71) | [V] |
| Detect 0.25R net edge | not feasible | [V] |
| "95% CI lower bound > 0" for modest edge | unlikely unless effect is large | [V] |

**[V] Conclusion:** The test can only confirm a *large* edge. This is acceptable **only** if INCONCLUSIVE is treated as INCONCLUSIVE (not pass, not fail-as-edge-absent). The spec already states this.

### Criteria coherence

| Criterion | Assessment | Label |
|---|---|---|
| Gross >=96 bp point estimate (test) | Strong economic floor; coherent with conservative cost. | [V] |
| Gross lower 95% CI >=50 bp | Very stringent at N=26; likely inconclusive unless edge is huge. Good for false-positive control. | [V] |
| Net expectancy >0 and lower 95% CI >0 at base | Same power issue; coherent. | [V] |
| Net return >0 at base and conservative | Point-estimate style; can pass on luck with small N, but combined with CI criteria and concentration/stability gates it is harder to game. | [A] |
| Min 15 test trades | Safeguard against tiny samples, not evidence of adequacy. 15 is low; 26 planned is marginal. | [V] |
| Concentration: no single trade >50% gross wins | Necessary but weak (one trade can be 49%). Also report top-3/ex-top-3 as spec requires. | [V] |
| Regime/dependence robustness | Required; good. But with 26 trades, regime splits will be tiny. | [A] |
| Block bootstrap (28-day blocks) on daily portfolio returns | Reasonable for serial correlation; 26-month test gives ~26 non-overlapping monthly blocks, borderline for bootstrap. Block length is assumption. | [A] |
| Episode-clustered bootstrap by entry quarter | Useful secondary check; quarters may contain 0-2 trades. | [A] |
| Agreement rule (both methods agree) | Conservative and good. May produce many INCONCLUSIVEs. | [V] |

### Decision outcomes

The spec defines PASS/FAIL/INCONCLUSIVE. This is correct. Required clarification:

- **PASS:** all A1-A14 pass.
- **FAIL:** any falsification criterion triggers (F1-F10) on adequate evidence.
- **INCONCLUSIVE:** F5 (<15 trades), dependence disagreement, wide CI crossing thresholds, or audit/data issue. Also when CI is too wide to confirm but point estimate is positive. 

**[R] Implementation report must pre-compute/report CI width and minimum detectable effect given realized N before interpreting PASS/FAIL.**

### Verdict

**PASS WITH CONDITIONS.** Criteria are conservative and mostly coherent. The main risk is not false PASS but over-interpreting an INCONCLUSIVE as "almost passed". The report must treat underpowered positive results as INCONCLUSIVE.

---

## 6) Data integrity & reproducibility contract

### Verified facts

| Check | Expected | Observed | Label |
|---|---|---|---|
| File | `backend/data/datasets/BTCUSDT-4h-20210101-20260901.json` | exists, 5.2 MB | [V] |
| SHA-256 | `35455c60128b536cfb44bdad0228655659aee0a916deda4f0a3eb30ccc24d0aa` | identical | [V] |
| Bars | 12,414 | 12,414 | [V] |
| First open | 2021-01-01T00:00:00Z | 2021-01-01T00:00:00+00:00 | [V] |
| Last open | 2026-08-31T20:00:00Z | 2026-08-31T20:00:00+00:00 | [V] |
| 4h continuity | 14400s deltas | 12413/12413 = 14400s, 0 gaps | [V] |
| Duplicates | 0 | 0 | [V] |
| Invalid OHLC | 0 | 0 | [V] |
| Timestamps tz-aware | all UTC | yes | [V] |
| Content fingerprint | `eceb7971a62d7101` (spec) | `eceb7971a62d7101` (recomputed by runner formula) | [V] |
| Dev bars | 4380 (2021-01-01..2023-01-01) | 4380, 2021-01-01T00:00:00Z..2022-12-31T20:00:00Z | [V] |
| Val bars | 2190 | 2190, 2023-01-01T00:00:00Z..2023-12-31T20:00:00Z | [V] |
| Quarantine bars | 1092 | 1092, 2024-01-01T00:00:00Z..2024-06-30T20:00:00Z | [V] |
| Test bars | 4752 | 4752, 2024-07-01T00:00:00Z..2026-08-31T20:00:00Z | [V] |
| Test untouched by 3AH/3AI | 3AH/3AI used up to 2024-07-01 only | confirmed by prior docs | [V] |

### Reproducibility contract (must hold for implementation/evaluation)

1. Load only `backend/data/datasets/BTCUSDT-4h-20210101-20260901.json`.
2. Assert file SHA-256 == `35455c60128b536cfb44bdad0228655659aee0a916deda4f0a3eb30ccc24d0aa` before any run.
3. Assert content fingerprint == `eceb7971a62d7101` using `runner.dataset_fingerprint` formula.
4. Assert 12,414 bars, first/last timestamps exact, 4h deltas, no dupes, no invalid OHLC.
5. Assert split counts: dev 4380, val 2190, quarantine 1092, test 4752.
6. Do not read DB for 4h evaluation (4h not ingested; DB historical 1h ends 2024-06-30).
7. Do not compute/report test-period performance metrics before implementation hash is frozen and audit passes.
8. Record git commit, dataset SHA-256, content fingerprint, cost scenario, and config hash in every run artifact.

### Verdict

**PASS.** Dataset and split contract are verified exactly.

---

## 7) Implementation architecture review

### Existing engine fit

| Capability | Existing component | Fit | Label |
|---|---|---|---|
| Next-open fill + latency | `BacktestEngine` / `costs.fill_price` / `apply_slippage` | Good fit | [V] |
| Fee/spread/slippage model | `BacktestCosts` (fee_rate, spread_rate, slippage_rate, latency_bars) | Fits if spread+slippage mapped carefully; impact must be included in adverse_rate or documented | [R] |
| Stop intrabar resolution | `outcome_contract.resolve_barriers` + engine stop handling | Good fit (gap-at-open handled) | [V] |
| End-of-data liquidation | engine closes open position at final close | Good fit | [V] |
| Signal/strategy interface | `StrategyAdapter` / `StrategyBase` in `backend/strategies` / registry in baselines? (two locations exist) | Needs care: there are two strategy systems (`backend/strategies/*` and `backend/app/services/backtest/baselines.py` + adapter). | [R] |
| Risk sizing | `RiskEngine` / engine sizing | Needs review for ATR-fixed-stop custom sizing | [R] |
| 4h file loading | runner loads from DB; file-based loading path needed | Must not mutate DB; add isolated loader or use existing file loader pattern | [R] |

### Recommendations (no implementation now)

1. **Isolated path:** `backend/strategies/research/btcusdt_4h_donchian_55_20_trend_v1.py` or `backend/app/services/backtest/research_strategies/` — NOT registered in production strategy lists, NOT added to DEMO bot defaults.
2. **Separate ID/version:** keep `btcusdt_4h_donchian_55_20_trend_v1` / `1.0.0`; never alias to existing `donchian_breakout`.
3. **Dedicated evaluation script:** `backend/scripts/run_stage3al_evaluation.py` (future) that hard-codes dataset hash, splits, frozen config, and refuses to run if hash mismatches.
4. **Reuse engine/cost/outcome primitives** where they match exactly; do not fork engine logic silently.
5. **Unit tests required before any run:** channel exclusion/current-bar rule, equal-to-channel no-entry, ATR20 SMA (not Wilder), stop fixed at entry_fill-2*ATR(signal), gap-through-stop fills at open, stop precedence over signal exit, no same-bar reentry, end-of-data liquidation, sizing cap binding, fee-aware cash cap, no lookahead (strategy sees <= t).
6. **No production registration:** do not add to `backend/app/services/backtest/baselines.py` STRATEGIES registry, do not add to `backend/strategies/` production registry, do not touch DEMO bot configs.
7. **Protect existing 3 strategies:** add/keep tests asserting frozen IDs/params unchanged.

### Verdict

**PASS WITH CONDITIONS.** Architecture can support this if implemented in an isolated path; main risk is accidental coupling to production registries or the DB loader.

---

## 8) Findings requiring explicit versioned amendment (if accepted)

The original 3AJ spec remains frozen. The following are **proposed amendments** for a versioned `v1.0.1-spec-clarification` (docs-only) before implementation:

1. **Effective-risk label:** "target risk 1%; effective risk <=1% and reduced when 50% exposure/cash cap binds; report both."
2. **Sizing reference:** size from signal-bar ATR/close reference; stop anchored to actual entry fill at `entry_fill - 2*ATR20[signal_bar]`; report planned vs realized risk.
3. **Exit precedence:** intrabar stop is evaluated on each bar including entry bar; channel-exit signal is evaluated at close and fills next open; if stop fills, channel exit is moot.
4. **Cost overlap definition:** spread, slippage, impact are additive adverse concessions unless measured execution data proves overlap; fee is separate.
5. **Closed-bar requirement:** only bars with `is_closed==true` (or dataset contract equivalent) are eligible.
6. **Fee-aware sizing:** available cash must cover notional + entry fee.

No parameter/rule/threshold change. These are clarifications preventing ambiguous implementation.

---

## Overall review decision

| Area | Decision | Notes |
|---|---|---|
| Economic hypothesis | **PASS (plausible, weakly supported)** | Coherent mechanism; no project evidence; not a reason to reject. |
| Cost model | **PASS WITH CONDITIONS** | Arithmetic correct; non-fee components unmeasured; overlap definition needed. |
| Specification ambiguity | **PASS WITH CONDITIONS** | Needs stop/sizing/precedence clarifications. |
| Sizing/stop consistency | **PASS WITH CONDITIONS** | Effective-risk label and fee-aware sizing must be explicit. |
| Statistical acceptance criteria | **PASS WITH CONDITIONS** | Conservative; underpowered for small edges; INCONCLUSIVE must remain first-class. |
| Data integrity | **PASS** | Hash, fingerprint, counts, splits, continuity all verified. |
| Implementation architecture | **PASS WITH CONDITIONS** | Isolated path only; no production/DEMO coupling. |

**Overall:** **CONDITIONAL PASS for proceeding to an isolated implementation-design/implementation stage** (not to test evaluation). Implementation may start only after the clarifications in Section 8 are recorded as a versioned spec amendment (or explicitly accepted as implementation-contract notes) and the implementation plan includes the required tests. Test-period evaluation remains blocked until implementation + independent audit pass.
