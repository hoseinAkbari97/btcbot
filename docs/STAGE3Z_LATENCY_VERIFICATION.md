# Stage 3Z — Latency Verification

## Proposed latency

`latency_bars: 1`

## Latency properties

| Property | Value |
| --- | --- |
| Latency bars | 1 |
| Cost scale | 1 |
| Fee rate | 0.001 |
| Spread rate | 0.0002 |
| Slippage rate | 0.0001 |

## Implications

- A 1-bar latency means that a signal generated on bar N is executed on
  bar N+1.
- This simulates a realistic execution delay.
- The latency is persisted in the experiment configuration and included in
  the configuration fingerprint.

Status: VERIFIED (configuration only; no execution).
