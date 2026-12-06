# Stage 3Z — Spread Verification

## Proposed spread rate

`spread_rate: 0.0002`

## Spread properties

| Property | Value |
| --- | --- |
| Spread rate | 0.0002 (0.02%) |
| Fee rate | 0.001 (0.1%) |
| Slippage rate | 0.0001 (0.01%) |

## Implications

- The spread represents the bid-ask spread as a fraction of the mid price.
- It is applied on entry and exit.
- It is persisted in the experiment configuration and included in the
  configuration fingerprint.

Status: VERIFIED (configuration only; no execution).
