# Stage 3Z — Cost Scale Verification

## Proposed cost scale

`cost_scale: 1`

## Cost scale properties

| Property | Value |
| --- | --- |
| Cost scale | 1 (no scaling) |
| Fee rate | 0.001 |
| Spread rate | 0.0002 |
| Slippage rate | 0.0001 |

## Implications

- A cost scale of 1 means the transaction costs are applied at their base
  values without any multiplier.
- This provides a baseline cost scenario.
- The cost scale is persisted in the experiment configuration and included
  in the configuration fingerprint.

Status: VERIFIED (configuration only; no execution).
