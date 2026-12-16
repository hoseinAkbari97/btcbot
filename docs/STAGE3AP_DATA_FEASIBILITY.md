# Stage 3AP — Data Feasibility

**Stage:** 3AP  
**Scope:** Data inventory and feasibility for the selected hypothesis.  
**Performance evaluation performed:** NO  
**Quarantine or untouched-test candles decoded:** NO

## 1. Data inventory

The repository contains one-line JSON candle datasets under
`backend/data/datasets/`, with a manifest at
`backend/data/datasets/manifest.json`.

| Timeframe | File | Bars | Expected | Gaps | Gap bars | SHA-256 |
|---|---|---:|---:|---:|---:|---|
| 5m | `BTCUSDT-5m-20210101-20260901.json` | 595,659 | 595,872 | 7 | 213 | `20f8f50d00edae02270e556351c82b90bfe0560bea1d4a1ff10226dd0d027681` |
| 15m | `BTCUSDT-15m-20210101-20260901.json` | 198,554 | 198,624 | 7 | 70 | `db4c327baa2f98e240260822be70f42df82779eb2a35792d917974e07f460780` |
| 1h | `BTCUSDT-1h-20210101-20260901.json` | 49,642 | 49,656 | 7 | 14 | `52e9ce9b8924bbcb9ed9c69a25017ec5547f7dce6dc79fd70657d9cc7ea8fe69` |
| 4h | `BTCUSDT-4h-20210101-20260901.json` | 12,414 | 12,414 | 0 | 0 | `35455c60128b536cfb44bdad0228655659aee0a916deda4f0a3eb30ccc24d0aa` |

The manifest reports the full file range `2021-01-01` through
`2026-08-31`, which includes forbidden periods. Stage 3AP inspected only
inventory metadata and the schema/first authorized development record. No
quarantine or untouched-test candle fields were parsed, summarized or used.

Dataset fingerprint: `eceb7971a62d7101`.

## 2. Available fields

The 4h dataset records include:

| Field | Type | Use |
|---|---|---|
| `open_time`, `close_time` | ISO timestamp | Bar identity, chronology |
| `open`, `high`, `low`, `close` | Decimal string | OHLC, indicators, stops, targets |
| `volume` | Decimal string | Activity/liquidity context (optional) |
| `quote_volume` | Decimal string | Notional activity (optional) |
| `trade_count` | String integer | Activity (optional) |
| `taker_buy_base_volume` | Decimal string | Directional flow proxy (optional) |
| `taker_buy_quote_volume` | Decimal string | Directional flow proxy (optional) |
| `is_closed` | String boolean | Closed-bar control |
| `symbol`, `timeframe` | String | Dataset identity |

The selected hypothesis requires only `open`, `high`, `low`, `close` and
closed-bar timestamps. Volume fields are available but are not part of the
frozen entry/exit rules.

## 3. Authorized periods and warm-up

| Period | Start | End exclusive | Bars | Use |
|---|---|---|---:|---|
| Development | `2021-01-01T00:00:00Z` | `2023-01-01T00:00:00Z` | 4,380 | Design/evaluation after authorization |
| Validation | `2023-01-01T00:00:00Z` | `2024-01-01T00:00:00Z` | 2,190 | Evaluation after authorization |
| Quarantine | `2024-01-01T00:00:00Z` | `2024-07-01T00:00:00Z` | — | **NOT AUTHORIZED** |
| Untouched test | `2024-07-01T00:00:00Z` | `2026-09-01T00:00:00Z` | — | **NOT AUTHORIZED** |

Warm-up is **230 completed 4h bars** inside each period. This covers SMA200
plus the 30-bar slope lag. A period's first eligible signal is at bar index
229 (zero-based). Indicator state never crosses a period boundary.

## 4. Data quality relevant to the strategy

- The 4h file has **zero gaps** across the full inventory range, so the
  authorized periods have continuous 4h bars.
- Other timeframes have a small number of gaps (7 each), but the selected
  strategy does not use them.
- All timestamps are UTC.
- Records include `is_closed`; the implementation must reject non-closed bars.
- Decimal strings must be handled as decimals, not binary floats, to preserve
  the repository's accounting conventions.
- The dataset is a Binance-style BTCUSDT proxy, not Nobitex execution data.

## 5. Data required by each hypothesis

| Hypothesis | Required data | Available? | Additional data that would help |
|---|---|---|---|
| H1 Volatility compression | 4h OHLCV | YES | Volume/taker flow for confirmation; historical spread |
| H2 Pullback continuation | 4h OHLCV | YES | Historical bid/ask and depth for fill realism |
| H3 Regime exposure | Daily OHLCV | YES | Volatility/risk-premium data; not essential |
| H4 Multi-timeframe momentum | 1d + 4h OHLCV | YES | Order flow; not available |
| H5 Range mean reversion | 4h/1h OHLCV | YES | Historical spread/depth; not available |

## 6. Data that is not available

The repository does **not** contain historical:

- order-book depth;
- bid/ask spread time series;
- funding rates;
- open interest;
- liquidation data;
- venue-specific (Nobitex) fills, fees or latency;
- per-trade execution logs for the historical proxy.

These are not fabricated or assumed. The frozen cost scenarios are the
mechanism for handling execution uncertainty.

## 7. Would additional data materially improve the research?

### 7.1 Historical spread and order-book depth

**Would help:** calibrate the 13 bp fee / 2–15 bp spread / 2–15 bp slippage /
0–5 bp impact assumptions and estimate realistic fill quality.

**Implication:** without it, the 50 bp base and 96 bp conservative scenarios
remain estimates. The strategy is evaluated against those estimates, not against
observed venue fills.

**Is a separate data-acquisition project justified now?** Not before the
selected strategy is implemented and evaluated on available data. Acquiring
historical L2/venue data is a substantial project and would not change the
frozen cost hurdle. It may be justified later if the candidate survives the
authorized evaluation and the remaining question is execution realism.

### 7.2 Funding, open interest, liquidation data

**Would help:** test derivatives-flow hypotheses or market-regime overlays.

**Implication:** the selected strategy is long-only spot and does not require
these data. Adding them would change the hypothesis and require a new
preregistration.

**Justified now?** No.

### 7.3 Volume and taker-flow data

**Already available:** `volume`, `quote_volume`, `trade_count`,
`taker_buy_base_volume`, `taker_buy_quote_volume`.

**Use:** optional diagnostics. The frozen strategy does not use them, so they
cannot become an undocumented filter after results are seen.

### 7.4 Nobitex-specific execution data

**Not available.** The dataset is a Binance-style BTCUSDT proxy. The candidate
is therefore a research hypothesis about BTCUSDT spot behavior, not a claim
about achievable Nobitex fills.

## 8. Feasibility conclusion

The selected hypothesis is implementable with the existing 4h OHLCV data and
does not require unavailable data. The main data limitation is execution
realism, which is handled by the frozen 34/50/96 bp cost scenarios rather than
by pretending order-book data exist.

No additional data acquisition is required before isolated implementation.
Additional spread/depth data may be justified later, separately, if the
candidate survives evaluation.
