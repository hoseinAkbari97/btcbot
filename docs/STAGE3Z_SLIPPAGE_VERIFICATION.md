# Stage 3Z — Slippage Verification

## Proposed slippage rate

`slippage_rate: 0.0001`

## Slippage properties

| Property | Value |
| --- | --- |
| Slippage rate | 0.0001 (0.01%) |
| Fee rate | 0.001 (0.1%) |
| Spread rate | 0.0002 (0.02%) |

## Implications

- The slippage represents the price impact of market orders as a fraction
  of the mid price.
- It is applied on entry and exit.
- It is persisted in the experiment configuration and included in the
  configuration fingerprint.

Status: VERIFIED (configuration only; no execution).
