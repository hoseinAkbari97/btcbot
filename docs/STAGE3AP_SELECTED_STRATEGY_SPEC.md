# Stage 3AP — Selected Strategy Specification

**Strategy:** `btcusdt_4h_trend_pullback_continuation_v1`  
**Version:** 1.0.0  
**Market:** BTCUSDT spot  
**Timeframe:** 4h, UTC, completed bars only  
**Direction:** long-only, no leverage, no shorting, no futures  
**Maximum open positions:** 1  
**Status:** preregistered specification only; not implemented; not evaluated;
not production-registered  
**Preregistration JSON SHA-256:** `a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484`

## 1. Purpose

The strategy tests a liquidity-provision/continuation hypothesis: in an
established BTC uptrend, a sharp short-horizon pullback can overshoot, and a
completed stabilization bar can mark the point where selling pressure has
abated. The trade targets the prior 30-bar high. It is **not** a Donchian
breakout and does not reuse the rejected candidate's entry rule.

## 2. Indicators (all on completed 4h bars)

Let `t` be the current completed bar index. All indicator values use bars up to
and including `t`; no future bar may enter a signal.

### 2.1 SMA200

```
SMA200[t] = (close[t-199] + ... + close[t]) / 200
```

Requires `t >= 199`.

### 2.2 SMA200 slope

```
slope[t] = SMA200[t] - SMA200[t-30]
```

Requires `t >= 229`. The uptrend condition is `slope[t] > 0`.

### 2.3 ATR20

```
TR[k] = max(high[k] - low[k],
            abs(high[k] - close[k-1]),
            abs(low[k]  - close[k-1]))

ATR20[t] = (TR[t-19] + ... + TR[t]) / 20
```

Requires `t >= 20` in addition to the warm-up. ATR is a simple average, not a
Wilder-smoothed ATR.

### 2.4 Prior 30-bar high

```
prior_high_30[t] = max(high[t-30], high[t-29], ..., high[t-1])
```

The current bar `t` is excluded. Requires `t >= 30`.

### 2.5 Warm-up

The first eligible signal index is `t = 229`. Each period is warmed up
independently; indicator state never crosses a period boundary.

## 3. Entry rules

At the close of completed bar `t`, with no open position:

1. `t >= 229`.
2. `close[t] > SMA200[t]`.
3. `SMA200[t] > SMA200[t-30]` (positive 30-bar slope).
4. `close[t] <= 0.96 * prior_high_30[t]` (at least a 4% pullback from the prior
   30-bar high).
5. `close[t] > close[t-1]` (completed up-bar / stabilization).

If all five conditions hold, the signal is valid for **exactly one bar**,
`t+1`. At the open of `t+1`:

```
E = quantize(open[t+1] * (1 + adverse_buy_rate), 0.000001, ROUND_HALF_UP)
target_price = prior_high_30[t]
```

Execution checks:

1. `target_price >= E * 1.02`; otherwise the signal expires with no trade.
2. `S_trigger = E - 2.0 * ATR20[t] > 0`; otherwise no trade.
3. Compute final size per Section 5; require `size * E >= 10.0 USDT`;
   otherwise no trade.

If any check fails, the signal expires. There is no standing order and no
same-bar re-entry.

## 4. Exit rules

The stop is fixed at entry. Close-based exits are evaluated only on completed
bars and execute at the next bar open. Stop priority is absolute.

### 4.1 Initial stop (fixed)

```
S_trigger = E - 2.0 * ATR20[t]
S_fill    = quantize(S_trigger * (1 - adverse_sell_rate), 0.000001, ROUND_HALF_UP)
```

The stop is active from the entry bar `t+1` onward.

- If a bar opens at or below `S_trigger`, the stop fills at that bar's open
  with adverse sell cost.
- Otherwise, if a bar's low is at or below `S_trigger`, the stop fills at
  `S_trigger` with adverse sell cost.
- The stop is not moved, trailed, or widened.

### 4.2 Target exit

If a completed bar closes at or above `target_price`, exit at the next bar open
with adverse sell cost and the sell fee. The target is the prior 30-bar high
fixed at signal time; it is not recalculated after entry. The strategy does not
assume an intrabar target fill.

### 4.3 Trend-break exit

If a completed bar closes below `SMA200` at that bar, exit at the next bar open
with adverse sell cost and the sell fee.

### 4.4 Time exit

```
bars_held = current_bar_index - entry_bar_index
```

If `bars_held >= 60` at a completed close, exit at the next bar open with
adverse sell cost and the sell fee.

### 4.5 Exit priority

1. Stop loss (intrabar, including the entry bar).
2. Target exit.
3. Trend-break exit.
4. Time exit.

If a stop and a close-based exit occur on the same bar, the stop wins.

### 4.6 End of data

Any open position is liquidated at the final bar close with adverse sell cost
and the sell fee.

## 5. Position sizing

```
equity = account equity at signal-bar close
planned_risk = equity * 0.01
E = actual entry fill from Section 3
S_fill = normal stop fill from Section 4.1
risk_per_unit = E - S_fill

raw_size        = planned_risk / risk_per_unit
exposure_cap    = (0.50 * equity) / E
cash_cap        = cash / (E * (1 + 0.0013))
size            = floor_to_step(min(raw_size, exposure_cap, cash_cap), 0.000001)
```

Requirements:

- `size * E >= 10.0 USDT`, otherwise no trade;
- `size * E <= 0.50 * equity` by construction;
- `size * (E - S_fill) <= 0.01 * equity` by construction at entry;
- no leverage, no borrowing, no shorting;
- one position at a time, no pyramiding, no averaging down.

`effective_risk_at_entry_pct = size * (E - S_fill) / equity` is reported for
every trade. Gap-through-stop losses can exceed the entry risk and must be
reported separately; they are not assumed away.

## 6. Cost model

Costs are applied once per leg. Fees are 13 bp per side. Adverse price
concession is `(half_spread + slippage + impact)` bp per side.

| Scenario | Fee/side | Half-spread | Slippage | Impact | Adverse/side | Round trip |
|---|---:|---:|---:|---:|---:|---:|
| Optimistic | 13 bp | 2 bp | 2 bp | 0 bp | 4 bp | 34 bp |
| Base | 13 bp | 5 bp | 5 bp | 2 bp | 12 bp | 50 bp |
| Conservative | 13 bp | 15 bp | 15 bp | 5 bp | 35 bp | 96 bp |

- Buy fill: `raw_price * (1 + (half_spread + slippage + impact)/10000)`.
- Sell fill: `raw_price * (1 - (half_spread + slippage + impact)/10000)`.
- Fee: `notional * 0.0013` on each leg.
- Costs are not lowered, netted, or applied twice.

## 7. Execution assumptions

- Signals use completed bars only; no future bar or intrabar high/low may enter
  the signal.
- Entry latency is one 4h bar: signal at close `t`, fill at open `t+1`.
- Close-based exits fill at the next bar open.
- Stops are intrabar and may fill at the stop or at a worse gap open.
- No partial fills.
- No same-bar re-entry.
- Prices are quantized to `0.000001` with `ROUND_HALF_UP`; quantities are
  floored to `0.000001`.
- The data are a Binance-style BTCUSDT proxy, not Nobitex venue fills.

## 8. Expected activity (unverified planning estimates)

| Item | Estimate |
|---|---|
| Round trips per year | 15–30 |
| Holding period | 6–60 bars (1–10 days) |
| Annualized turnover | 5–12× deployed notional |
| Average exposure | Expected to be well below the 50% cap; report actual |
| Cash periods | Possible and acceptable; no forced trading |

These are expectations, not historical results.

## 9. Data requirements

- 4h BTCUSDT OHLCV, UTC, closed bars.
- Required fields: `open`, `high`, `low`, `close`, `is_closed`.
- Optional diagnostic fields: `volume`, `quote_volume`, `trade_count`,
  `taker_buy_base_volume`, `taker_buy_quote_volume`.
- Dataset: `backend/data/datasets/BTCUSDT-4h-20210101-20260901.json`
  (SHA-256 `35455c60128b536cfb44bdad0228655659aee0a916deda4f0a3eb30ccc24d0aa`).
- No order-book, spread, funding, open-interest or liquidation data are
  required or available.
- Authorized periods only: development `2021-01-01` → `2023-01-01`,
  validation `2023-01-01` → `2024-01-01`. Quarantine and untouched test are
  forbidden.

## 10. Known failure modes

1. **False stabilization.** The up-bar is noise and price continues lower.
2. **Trend reversal.** The pullback is the start of a regime break, not a
   continuation.
3. **Gap-through stop.** A gap below the stop realizes more than 1% risk.
4. **Target never reached.** The prior high is too far or the trend stalls;
   time/trend exits realize a loss.
5. **Regime dependence.** The strategy may only work in orderly uptrends and
   fail in choppy or bear markets.
6. **Low sample size.** 15–30 trades/year over three authorized years may still
   be insufficient for stable inference.
7. **Parameter fragility.** The 4% pullback, 2×ATR stop and 60-bar limit are
   fixed research choices, not optimized values; their economic validity is
   unproven.
8. **Execution proxy.** Binance-style OHLCV and estimated costs may not match
   Nobitex fills.
9. **Concentration.** A few large winners may dominate; the evaluation must
   report top-1, top-3 and ex-top-3 P&L.

## 11. Explicit non-goals

- No parameter search, optimization, machine learning, or alternative-rule
  selection.
- No shorting, leverage, futures, funding arbitrage, or market making.
- No production/DEMO registration.
- No LIVE trading.
- No quarantine or untouched-test access.
- No claim of profitability before independent evaluation.

## 12. Freeze statement

This specification is frozen by the preregistration JSON whose SHA-256 is
`a63a17f51c5ddd3c10c4380ba1fd61d13a2e03ba3a3358b5fdfc3922d995c484`.
Any change to a rule, parameter, cost assumption, period or gate invalidates the
experiment and requires a new versioned preregistration with a documented
reason. No change may be made after observing results.
