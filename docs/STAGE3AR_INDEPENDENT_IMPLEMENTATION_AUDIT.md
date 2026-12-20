# Stage 3AR — Independent Implementation Audit

**Status:** PASS — READY FOR DEVELOPMENT/VALIDATION EVALUATION  
**Audit date:** 2026-12-20  
**Stage:** 3AR (independent implementation audit and freeze; no performance evaluation)  
**Candidate:** `btcusdt_4h_trend_pullback_continuation_v1` version `1.0.0`  
**Frozen Stage 3AP preregistration SHA-256:** `a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484`  
**Stage 3AQ implementation commit:** `f99bff43bee7906aaae047034a1a2745553fd0a6`  
**Stage 3AQ documentation commit:** `f9527c0f3abb9b00283adde05c696c3c23b1c076`  
**Audit corrections:** `8d91f2fede5ffd4f8cbcb343e901e3bc882bdaba`, `ed402ef0caf38aff981fa1af759eb1a71498a211`  
**Independent audit tests:** `b17f259c6c425593b17c781c70e756d81a043366`, `fc5411fab792f340d7eaa1290f5717596a685907`

## 1. Scope and constraints

This is an independent code-and-test audit of the isolated Stage 3AQ implementation
against the frozen Stage 3AP specification. No strategy performance was evaluated. No
historical dataset was loaded or inspected. No development, validation, quarantine,
or untouched-test backtest was run. No DEMO or LIVE code, registry, position, order,
portfolio, database, or Docker volume was modified.

The audit independently recomputed indicators, signal gates, sizing, stop/target
fills, exits, fees, adverse cost components, and ledger accounting using Decimal
arithmetic in `backend/tests/test_stage3ar_independent_audit.py`. The test file does
not use the strategy's own indicator functions to generate expected values.

## 2. Repository and frozen-artifact verification

Verified on branch `main`:

| Item | Verified value |
|---|---|
| Frozen preregistration file | `docs/research/stage3ap/preregistration.json` |
| Recomputed frozen preregistration SHA-256 | `a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484` |
| Frozen Stage 3AP selected spec SHA-256 | `353ccfb147979f3277e593d23636711538f41c084578419a1b5cbf0e009ae364` |
| Frozen Stage 3AP SHA256SUMS SHA-256 | `a276f15dcceaf9419176ea9efe62ba6da8f5702dff250be55ceb070d9b0f02ca` |
| Stage 3AP decision commit | `c416811f3df92885bb4b979304edffcfa9aeeea2` |
| Stage 3AQ original implementation commit | `f99bff43bee7906aaae047034a1a2745553fd0a6` |
| Stage 3AQ documentation commit | `f9527c0f3abb9b00283adde05c696c3c23b1c076` |
| Protected-path diff against `c416811` | empty (Stage 3AP files, Stage 3AL/3AM code, costs, market-data schema unchanged) |

Stage 3AQ source and test hashes:

| Artifact | Original hash at Stage 3AQ | Current hash after audit corrections |
|---|---|---|
| `backend/app/services/backtest/stage3aq/__init__.py` | `082eea048e308712bea9025e94312de510faf652b75cf0b2689a6cab55f1089c` | `082eea048e308712bea9025e94312de510faf652b75cf0b2689a6cab55f1089c` |
| `btcusdt_4h_trend_pullback_continuation.py` | `1c1667f71b7c1fda653758cb634536b9c5fb46203d89f330f6c21c94dfe7ddb9` | `6f3635715b4f65362b3019dcd0d22b3d237c121fb8777825eac714b08b40c8a6` |
| `backend/tests/test_stage3aq_trend_pullback_continuation.py` | `dc1e77bbd96b52029d87339f9a565e2a7cc97c61437ebad1971b8ac29502deb8` | `dc1e77bbd96b52029d87339f9a565e2a7cc97c61437ebad1971b8ac29502deb8` |
| `backend/tests/test_stage3ar_independent_audit.py` | not present in Stage 3AQ | `fafce6d8737cb0c622958bdd90e11b2c491cfbc2fd1042a393a992e04d8464ff` |

The original Stage 3AQ `docs/research/stage3aq/SHA256SUMS` matches the files as of
commit `f9527c0` (original implementation hash `1c1667...`). The source hash changed
only through the isolated audit-correction commits `8d91f2f` and `ed402ef`; the
original Stage 3AQ commit and documentation packet remain in Git history. The
current corrected hash is recorded in this audit and in
`docs/research/stage3ar/independent_audit.json`.

## 3. Corrections found and applied during this audit

The original Stage 3AQ source (`f99bff4`) had four audit findings that were corrected
in isolated commits before the final audit test and documentation commits:

1. **`8d91f2f` — cost-component decomposition and input validation.**
   - Split entry and exit adverse costs from the actual per-leg adverse dollar amount
     rather than recomputing spread/slippage independently and putting all residual
     into impact.
   - Track entry impact separately so entry and exit components are additive.
   - Require open timestamps to align to the 4-hour UTC grid.
   - Require `close_time` to be within one second of `open_time + 4h`.
   - Remove premature quantization of planned risk (`equity * 0.01` is used directly).
   - Check minimum notional using the frozen expression `size * E >= 10.0`, not the
     rounded notional field.
   - Report effective risk from the unrounded `size * (E - S_fill) / equity` before
     ledger quantization.

2. **`ed402ef` — preserve zero impact for the optimistic scenario.**
   - Split adverse cost from frozen per-side rates applied to the reference notional.
   - Allocate rounding residuals without making any component negative.
   - When the frozen impact rate is zero (optimistic), `impact_cost` remains exactly
     zero.

3. **`b17f259`, `fc5411f` — independent audit tests.**
   - Added a 23-test independent suite that recomputes indicators, signal gates,
     sizing, fills, cost components, and cash/equity accounting without calling the
     strategy's indicator helpers for expected values.

No frozen Stage 3AP parameter, rule, cost scenario, evaluation period, or gate was
altered. No economic hypothesis or specification interpretation was changed; the
corrections bring the implementation into closer literal conformance with the frozen
formulas and accounting identities.

## 4. Audit results by domain

### 4.1 Trend definition — PASS

- `SMA200[t]` is the exact arithmetic mean of `close[t-199..t]` with `t >= 199`.
- Slope is exactly `SMA200[t] - SMA200[t-30]` with `t >= 229`.
- Uptrend requires both strict inequalities `close[t] > SMA200[t]` and
  `SMA200[t] > SMA200[t-30]`.
- Independent tests verify exact slope equality fails even when `close > SMA200`,
  and exact `close == SMA200` fails even when slope is positive.
- No future or current-bar leakage: `entry_signal(t)` only reads bars `<= t`.

### 4.2 Pullback definition — PASS

- `prior_high_30[t]` is the maximum of highs `t-30..t-1`; the current bar is
  excluded. Exact window boundaries (`t-30` included, `t-31` excluded, `t` excluded)
  are independently tested.
- Pullback uses exact Decimal comparison
  `close[t] <= (1 - 0.04) * prior_high_30[t]`.
- Exact boundary `close == 0.96 * prior_high` passes; `+0.000001` fails.

### 4.3 Stabilization — PASS

- Condition is strict `close[t] > close[t-1]`.
- Equal close fails; `close[t-1] + 0.000001` passes.
- Signal is evaluated only at completed bars; future bars cannot change an earlier
  signal.

### 4.4 Entry — PASS

- All five entry conditions are conjunctive and evaluated at completed bar `t`.
- First eligible signal index is `t = 229`; `230 + 1` bars are required for an
  executable entry, matching warm-up plus one-bar latency.
- Signal validity is exactly one bar.
- Entry fills at `open[t+1]` with adverse buy concession and quantizes
  `E = quantize(open[t+1] * (1 + adverse_buy_rate), 0.000001, ROUND_HALF_UP)`.
- Target is `prior_high_30[t]` fixed at signal time.
- Target feasibility check is inclusive at `target_price >= E * 1.02`; exact
  equality passes and `target - 0.000001` expires the signal.
- Non-positive stop check uses `S_trigger = E - 2.0 * ATR20[t] > 0`; non-positive
  values expire the signal.
- No same-bar signal execution, no standing order, no pyramiding, no overlapping
  positions, and no same-bar re-entry after an exit bar.

### 4.5 Stop and target — PASS

- ATR20 is the simple average of true ranges over `t-19..t`, using previous close;
  not Wilder-smoothed. Exact index requirements are enforced.
- Stop is fixed at entry: `S_trigger = E - 2.0 * ATR20[t]`; trigger is used at
  6-decimal price quantum, consistent with the frozen price-quantum rule.
- Stop fill is `quantize(S_trigger * (1 - adverse_sell_rate), 0.000001, ROUND_HALF_UP)`.
- Stop is active on the entry bar onward.
- Intrabar stop triggers when `low <= S_trigger`; if the bar opens at or below
  `S_trigger`, it fills at that bar's open with adverse sell cost; otherwise at
  `S_trigger` with adverse sell cost. Equality triggers.
- Target exit requires a completed close `>= target_price` and fills at the next
  bar's open with adverse sell cost and sell fee. Intrabar high alone never fills.
- Stop precedence is absolute: same-bar stop beats target/trend/time; a gap stop at
  the next open beats a pending close-based exit.
- End-of-data liquidates an open position at the final bar close with adverse sell
  cost and sell fee unless a stop already triggered.

### 4.6 Other exits — PASS

- Trend-break exit requires a completed close strictly below `SMA200[that bar]` and
  fills at the next open.
- Time exit uses literal `bars_held = current_bar_index - entry_bar_index >= 60`
  at a completed close and fills next open; a time exit at 60 therefore has a ledger
  `holding_bars` of 61, matching the frozen definition.
- Exit priority is stop > target > trend-break > time exit.
- End-of-data handling and next-open timing are independently tested.

### 4.7 Position sizing — PASS

- Planned risk is `equity_at_signal_close * 0.01`.
- Entry price is execution fill `E`; stop fill is normal `S_fill`.
- Risk per unit is `E - S_fill`.
- Exposure cap is `(0.50 * equity) / E`.
- Cash cap is `cash / (E * (1 + 0.0013))` using the frozen fee rate.
- Size is `floor_to_step(min(raw_size, exposure_cap, cash_cap), 0.000001)`.
- Minimum notional is enforced on exact `size * E >= 10.0 USDT`.
- Independent tests verify exact cap selection, quantity rounding, effective risk
  formula, exposure bound, and the exact minimum-notional boundary.
- One position only; no leverage, borrowing, shorting, pyramiding, or averaging down.
- Gap-through-stop realized losses exceed initial entry risk and remain visibly
  reported through `net_pnl`, `realized_r`, `exit_reference_price`, and
  `initial_stop_trigger`.

### 4.8 Cost model — PASS

| Scenario | Fee/side | Half-spread/side | Slippage/side | Impact/side | Adverse/side | Round trip |
|---|---:|---:|---:|---:|---:|---:|
| Optimistic | 13 bp | 2 bp | 2 bp | 0 bp | 4 bp | 34 bp |
| Base | 13 bp | 5 bp | 5 bp | 2 bp | 12 bp | 50 bp |
| Conservative | 13 bp | 15 bp | 15 bp | 5 bp | 35 bp | 96 bp |

- Buy fills apply `1 + adverse_rate` once; sell fills apply `1 - adverse_rate` once.
- Fees are `notional * 0.0013` once per leg.
- Components are separate, non-negative, additive, and match nominal rates within
  sub-micro accounting rounding.
- Optimistic impact is exactly zero.
- No cost was lowered, netted across legs, omitted, or applied twice.

### 4.9 Data validation and edge cases — PASS

The runner deterministically rejects: wrong symbol, wrong timeframe, unclosed
candles, naive or non-UTC timestamps, timestamps off the 4h UTC grid, malformed
`close_time`, non-finite or non-positive prices, negative volume, inconsistent OHLC,
insufficient warm-up (`< 231` bars), duplicate timestamps, out-of-order timestamps,
missing 4h intervals, empty input, and single-bar input. Validation fails safely
before any accounting mutation.

### 4.10 Lookahead and temporal integrity — PASS

- Signals read only bars up to `t`; `prior_high` excludes current bar.
- Current-bar close/high/low are used only for explicitly permitted signal-bar
  close decisions, stop trigger checks, or end-of-data liquidation.
- Incomplete candles are rejected.
- Entry always occurs at `t+1` open after signal `t`; close-based exits always fill
  at the next open after the completed close signal.
- Mutating future bars after a completed signal or completed trade does not change
  the earlier signal, earlier trade, or earlier equity curve.
- Warm-up requirement is independently verified: `entry_signal(228)` is `None`;
  `entry_signal(229)` is eligible with sufficient input length.

### 4.11 Execution and accounting — PASS

- Entry and exit timestamps are ordered (`entry_execution >= signal`; exit after
  entry).
- Entry cash decrease equals `entry_notional + entry_fee`.
- Exit cash increase equals `exit_notional - exit_fee`.
- Per-trade identities hold exactly:
  - `fees = entry_fee + exit_fee`
  - `total_cost = fees + spread + slippage + impact`
  - `net_pnl = gross_pnl - total_cost`
  - `gross_pnl = quantize((exit_reference - entry_reference) * quantity)`
  - `net_pnl = (exit_notional - exit_fee) - (entry_notional + entry_fee)`
- Multi-trade intermediate equity-curve cash transitions reconcile per trade, not
  only at final equity.
- `final_equity = initial_equity + sum(net_trade_pnl)` with zero residual.

### 4.12 Architecture and isolation — PASS

- Stage 3AQ imports only standard-library modules and the public `CandleData` /
  `Timeframe` schema.
- No production registry registration; `STRATEGY_ID` absent from `default_registry`.
- No database, network, filesystem, Docker, DEMO, LIVE, or old Donchian dependency.
- No Stage 3AL/3AM code changes; no protected-path diff against `c416811`.
- No unnecessary coupling or hidden global state; runner is deterministic.

## 5. Test quality audit

The original 41 Stage 3AQ tests cover all 25 requested functional areas and pass,
but several rely on module helpers/constants for expected values and do not exercise
multi-trade continuity or the exact minimum-notional / risk-cap sizing boundary
independently. The new 23-test independent audit suite compensates with independent
Decimal recomputation, exact threshold boundaries, full-series signal boundaries,
cap-specific sizing checks, multi-trade intermediate accounting, gap-loss visibility,
and future-mutation checks. No existing test was weakened or removed. All tests are
deterministic, order-independent, and synthetic-only.

Verification results:

```bash
pytest backend/tests/test_stage3aq_trend_pullback_continuation.py \
       backend/tests/test_stage3ar_independent_audit.py \
       backend/tests/test_stage3aj_preregistration.py \
       backend/tests/test_stage3aj_v101_amendment.py \
       backend/tests/test_stage3al_btcusdt_4h_donchian_55_20.py \
       backend/tests/test_stage3am_harness_audit.py \
       -o addopts='' -q -p no:xdist
# 135 passed (41 Stage 3AQ + 23 Stage 3AR + 71 related)

ruff check backend/app/services/backtest/stage3aq \
           backend/tests/test_stage3aq_trend_pullback_continuation.py \
           backend/tests/test_stage3ar_independent_audit.py
# All checks passed!

ruff format --check backend/app/services/backtest/stage3aq \
                   backend/tests/test_stage3aq_trend_pullback_continuation.py \
                   backend/tests/test_stage3ar_independent_audit.py
# 4 files already formatted

mypy backend/app/services/backtest/stage3aq
# Success: no issues found in 2 source files
```

## 6. Non-blocking observations and outstanding issues

1. **Stop trigger quantization interpretation.** The frozen spec explicitly
   quantizes `E` and `S_fill` to `0.000001 ROUND_HALF_UP` and states generally that
   prices are quantized to `0.000001 ROUND_HALF_UP`. The implementation also
   quantizes `S_trigger` to the price quantum before comparisons and before computing
   `S_fill`. This is the consistent reading of the frozen price-quantum rule; it is
   documented here as an interpretation for the next-stage harness to preserve.
2. **Gap-through reporting obligation.** Gap-through stops are present in the trade
   ledger and identifiable by `exit_reason == "stop_loss"` with
   `exit_reference_price < initial_stop_trigger`; realized losses and R-multiples
   retain the full gap loss. Stage 3AS reporting must explicitly report gap-through
   stop losses separately from normal stop losses as required by the frozen spec.
3. **Historical packet hash note.** `docs/research/stage3aq/SHA256SUMS` records the
   original Stage 3AQ source hash at commit `f9527c0`. The corrected source hash is
   recorded in this Stage 3AR audit; the original implementation commit is preserved
   in Git history.
4. **No performance conclusion.** Passing this audit authorizes only readiness for a
   separate Stage 3AS authorization step. It does not authorize historical
   evaluation by itself.

## 7. Final decision

**PASS — READY FOR DEVELOPMENT/VALIDATION EVALUATION**

Historical evaluation is **not** authorized by this audit. Stage 3AS requires
explicit authorization before any development or validation run. Quarantine and
untouched-test data remain forbidden.
