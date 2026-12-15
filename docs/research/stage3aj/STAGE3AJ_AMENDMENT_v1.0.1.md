# Stage 3AJ — Amendment v1.0.1 (Implementation Clarifications Only)

**Status:** FROZEN AMENDMENT (docs/spec clarification; no economic-parameter change)  
**Date:** 2026-12-15  
**Amends:** `docs/STAGE3AJ_STRATEGY_PREREGISTRATION.md` / `docs/research/stage3aj/stage3aj_preregistration.json` (v1.0.0, frozen 2026-12-14T10:48:46Z)  
**Candidate:** `btcusdt_4h_donchian_55_20_trend_v1` (unchanged)  
**Depends on:** `docs/STAGE3AK_INDEPENDENT_SPEC_REVIEW.md`, `docs/STAGE3AK_IMPLEMENTATION_READINESS.md`

## 0. Preservation / change-control statement

- The original v1.0.0 preregistration is **preserved unchanged** (file and git history). This amendment is a separate versioned document.
- **No economic parameters change.** Entry/exit lookbacks (55/20), ATR period (20), stop multiple (2.0), risk target (1%), max exposure (50%), max positions (1), direction (long-only spot), leverage (none), timeframe (4h), market (BTCUSDT), cost scenarios/gate thresholds, splits, and test period are identical to v1.0.0.
- This amendment resolves implementation ambiguities identified in Stage 3AK. It does **not** authorize parameter tuning, strategy redesign, test-period inspection, or LIVE trading.

## 1. Effective risk (target vs actual)

The **1% risk input is a target, not a guarantee**.

- `target_risk_fraction = 0.01` (configured, unchanged).
- `planned_risk_amount = equity_at_signal_close * target_risk_fraction`.
- The 50% max-exposure cap and available-cash/fee constraint may reduce position size below the target-risk size. Therefore **effective risk at execution can be lower than 1%**.
- The 1% target must **never** be exceeded by sizing. A stop gap-through may produce a realized loss larger than planned risk; that is execution risk and must be reported separately (not labeled as configured risk).

The implementation must report separately (per trade and in aggregates):
- `target_risk_pct` (configured = 1.00%)
- `planned_risk_amount_quote` (= equity_at_signal_close * 0.01)
- `actual_position_notional_quote` (= size * entry_fill_price)
- `effective_risk_at_entry_quote` (= size * stop_distance_price) — risk if filled at entry and stop filled at stop price before costs
- `effective_risk_at_entry_pct` (= effective_risk_at_entry_quote / equity_at_signal_close)
- `effective_risk_after_costs_quote` (where calculable) = `(size * stop_distance_price) + entry_fee + exit_fee_at_stop_fill + adverse_slippage_cost_at_entry_and_stop` (reported as planned-at-entry estimate; realized stop cost uses actual stop fill)
- `cap_binding` / `binding_constraint` (`none|exposure_cap|cash_cap|lot_rounding|min_notional`)

**Invariant:** `effective_risk_at_entry_pct <= target_risk_pct + rounding_tolerance` except where rounding tolerance is explicitly bounded and reported; it must never be reported as 1% when a cap reduced it.

## 2. Stop and sizing anchoring

Definitions (all fixed at signal bar t, except fill price):

- `signal_close = close[t]`
- `signal_atr20 = ATR20[t]` (SMA of TR over bars t-19..t; see §5)
- `stop_distance_price = 2 * signal_atr20` (price units, fixed at signal bar; **never recalculated**)
- `entry_fill_price` = actual next-bar-open fill price after adverse execution concession (see §4)
- `initial_stop_price = entry_fill_price - stop_distance_price`

Stop behavior:
- Fixed after entry. **Never moves up, never moves down, never recalculated** from subsequent ATR values.
- Active from the entry bar onward (intrabar evaluation).
- No trailing stop. No break-even move. No target.

Sizing (uses signal-bar reference; reports realized risk at fill):
- `planned_risk_amount = equity_at_signal_close * 0.01`
- `raw_notional_by_risk = planned_risk_amount * signal_close / stop_distance_price`
- `max_notional_by_exposure = 0.50 * equity_at_signal_close`
- `max_notional_by_cash = available_cash_quote - reserved_entry_fee_quote` (fee-aware; see §6)
- `capped_notional = min(raw_notional_by_risk, max_notional_by_exposure, max_notional_by_cash)`
- `size = floor_to_lot(capped_notional / expected_entry_fill_price)` where `expected_entry_fill_price` is the next-open reference used for sizing; if unavailable, use `signal_close * (1 + adverse_entry_concession_rate)` as conservative sizing estimate. Implementation must document which reference is used.
- `actual_entry_notional = size * entry_fill_price`
- `realized_risk_at_fill_quote = size * stop_distance_price` (same dollar distance; anchored stop means distance from fill is fixed)
- `realized_risk_at_fill_pct = realized_risk_at_fill_quote / equity_at_signal_close`

Reporting rule: report both planned (signal reference) and realized-at-fill risk. A gap between signal close and entry fill may change exposure/notional slightly; the stop distance in price units remains `2*ATR20[signal_bar]`.

## 3. Stop and channel-exit precedence / event sequence

Only completed 4h bars may generate signals (§5). Intrabar stop evaluation uses completed bars' OHLC once known.

Event sequence for each bar `b` (chronological):

1. **Bar opens (b):** if a pending entry order exists for b (signal was on b-1), fill entry at `open[b]` with adverse entry concession/fee. If a pending channel-exit order exists for b (signal was on b-1), fill exit at `open[b]` with adverse exit concession/fee. Entry and exit cannot both be pending for the same bar (one position max; no same-bar re-entry).
2. **After entry fill (same bar b):** position becomes open with fixed `initial_stop_price`. Intrabar stop evaluation is active on this same bar.
3. **Intrabar stop check (bar b, while position open):** evaluate stop using OHLC of bar b.
   - Long stop triggers if `low[b] <= initial_stop_price`.
   - Fill reference: if `open[b] <= initial_stop_price` (gap through at open), fill at `open[b]` minus adverse exit concession (worse than stop). Else fill at `initial_stop_price` minus adverse exit concession.
   - A stop fill closes the position immediately. **A stop triggered intrabar takes precedence over any channel-exit order that would otherwise execute at next open.**
4. **Bar closes (b):** only if position is still open (no stop fill on b) and bar b is completed, evaluate channel-exit signal: `close[b] < lower_channel[b]` => submit exit for next bar open (b+1). Entry signals are evaluated only when flat.
5. **End of data:** if still open after final completed bar is processed, liquidate at final bar close with adverse exit concession/fee.

Additional rules:
- No same-bar re-entry after any exit.
- A stop and a channel-exit signal may both be "armed" in concept on the same bar, but only the stop can fill intrabar; the channel exit is next-open only. Therefore intrabar stop always wins over pending/possible next-open channel exit.
- If an entry fills on bar b and the stop is hit on bar b (including gap-through at open), the trade is opened and closed on bar b per the sequence above; this is allowed and must be recorded.
- Stop execution is not guaranteed at trigger price; gaps/slippage are modeled.

## 4. Cost mapping (additive; hurdle unchanged)

The preregistered cost hurdle is unchanged: **96 bp RT conservative hard floor; 50 bp RT base lower-CI floor** (BTCUSDT). Do not lower.

Cost components (per side, basis points of traded notional):

| Component | Optimistic | Base | Conservative | Evidence |
|---|---:|---:|---:|---|
| Trading fee | 13 | 13 | 13 | Documented current Nobitex base-tier BTCUSDT taker (retrieved 2026-11-14); historical/account tier unknown |
| Half-spread | 2 | 5 | 15 | Estimated, not measured |
| Slippage | 2 | 5 | 15 | Estimated, not measured |
| Market impact | 0 | 2 | 5 | Estimated, not measured |
| **Total per side** | **17** | **25** | **48** | sum |
| **Round trip** | **34** | **50** | **96** | 2 legs |

Mapping rule:
- **Fee** is a separate explicit cost (charged on notional at entry and exit). Default assumption: taker fee.
- **Half-spread + slippage + market impact** are modeled as additive adverse execution concessions unless measured evidence establishes overlap. They are applied in the adverse direction (buy higher, sell lower) on each fill, including stop fills.
- No spread/slippage/impact component is silently omitted; no component is double-counted as both fee and concession.
- The implementation must expose the decomposition in config/reporting (`fee_rate_bp`, `half_spread_bp`, `slippage_bp`, `impact_bp`) and also the aggregate adverse concession used by the fill model.
- For the existing engine `BacktestCosts` mapping: `fee_rate = 13bp`; `spread_rate + slippage_rate = (half_spread + slippage + impact) / 10000` per side; `latency_bars = 1`. The mapping must be documented in code and tests.
- BTCIRT stress scenarios remain secondary/non-primary and are not used for BTCUSDT pass/fail.

## 5. Closed-bar-only eligibility

- Only **completed 4h candles** may generate entry or channel-exit signals.
- Donchian channels exclude the current signal candle: `upper = max(high[t-N]..high[t-1])`, `lower = min(low[t-M]..low[t-1])`.
- ATR20 uses completed bars through `t` as specified (`TR[t]` included; no future bars).
- Incomplete candles must be rejected/ignored by the data loader/evaluation contract.
- No lookahead: strategy decisions for bar t may use only bars <= t.

## 6. Fee-aware cash and order sizing

Sizing must account for:
- available cash (quote currency)
- entry fee reserve (`size * expected_entry_price * fee_rate`)
- max exposure (`0.50 * equity_at_signal_close`)
- quantity precision / lot-size increments
- minimum notional / minimum quantity
- exchange-specific constraints

Rules:
- Do **not** assume the placeholder minimum notional of 10 USDT is verified exchange information. It is a configurable placeholder marked `unverified_placeholder` until venue-confirmed.
- `quantity_step`, `min_notional`, `min_qty`, and price/qty precision are configurable constraints with explicit source/status.
- Size is rounded **down** to the allowed lot/quantity step.
- If rounded size is below min qty/notional or available cash cannot cover notional+fee, skip the entry and record reason.
- Never produce negative cash, negative size, or exposure above cap.
- Long-only spot: no borrowing, no leverage.

## 7. Implementation/test invariants (binding)

1. No lookahead / no incomplete-bar signals.
2. Stop fixed at `entry_fill - 2*ATR20[signal_bar]`.
3. Intrabar stop precedence over next-open channel exit.
4. Fee-aware sizing; no negative cash; no exposure > 50%.
5. Costs additive and decomposed; 96 bp hurdle unchanged.
6. Test-period (2024-07-01T00:00:00Z..2026-09-01T00:00:00Z) unused for implementation/debugging/selection.
7. Original v1.0.0 spec preserved unchanged.

## 8. Acceptance

This amendment is accepted for implementation only when:
- original v1.0.0 JSON remains byte-identical in meaning and preserved in git;
- amendment tests pass;
- implementation follows this amendment exactly;
- independent audit confirms traceability.
