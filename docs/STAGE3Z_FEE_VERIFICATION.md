# Stage 3Z — Fee Verification

## Proposed fee rate

`fee_rate: 0.001`

## Fee properties

| Property | Value |
| --- | --- |
| Fee rate | 0.001 (0.1%) |
| Spread rate | 0.0002 (0.02%) |
| Slippage rate | 0.0001 (0.01%) |

## Implications

- The fee represents the exchange trading fee as a fraction of the trade value.
- It is applied on entry and exit.
- It is persisted in the experiment configuration and included in the
  configuration fingerprint.

Status: VERIFIED (configuration only; no execution).
