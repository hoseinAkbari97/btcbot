# Stage 3Z — Accounting Currency Verification

## Proposed accounting currency

`accounting_currency: "USDT"`

## Verification

| Property | Value |
| --- | --- |
| Accounting currency | USDT |
| Initial capital | 100,000,000 USDT |
| Symbol | BTCUSDT |
| Timeframe | 1h |

## Implications

- All profits and losses are denominated in USDT.
- The strategy trades BTCUSDT, so the base asset is BTC and the quote asset
  is USDT.
- No currency conversion is required.
- The accounting currency is persisted in the experiment configuration and
  included in the configuration fingerprint.

Status: VERIFIED (configuration only; no execution).
