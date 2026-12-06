# Stage 3Z — Risk Limits Verification

## Proposed risk limits

`risk_limits: null` (no explicit risk limits in the proposed configuration).

## Risk limit properties

| Property | Value |
| --- | --- |
| `risk_limits` | `null` (no limits specified) |
| `allow_short` | `false` (no short positions) |
| `initial_capital` | 100,000,000 USDT |

## Implications

- No position size limit is enforced beyond the strategy's internal risk
  fraction (1% of capital per trade).
- No maximum drawdown limit is enforced.
- No maximum concurrent position limit is enforced.
- No leverage limit is enforced.

## Verification

- Risk limits are persisted in the experiment configuration.
- No risk limit changes are allowed after registration.
- The strategy's internal `risk_fraction=0.01` provides per-trade risk control.

Status: VERIFIED (configuration only; no execution).
