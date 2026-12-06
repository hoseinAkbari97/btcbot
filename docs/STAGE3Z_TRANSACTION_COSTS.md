# Stage 3Z — Transaction-Cost Verification

## Frozen transaction-cost assumptions

| Parameter | Value | Source |
| --- | --- | --- |
| `fee_rate` | 0.001 | frozen default |
| `spread_rate` | 0.0002 | frozen default |
| `slippage_rate` | 0.0001 | frozen default |
| `latency_bars` | 1 | frozen default |
| `cost_scale` | 1 | frozen default |
| `initial_capital` | 100,000,000 USDT | proposed |
| `allow_short` | false | proposed |

### Limitations

These are the project's frozen research defaults. They are not empirically
calibrated to Binance execution. Any result is conditional on them.

### Provenance

All transaction-cost assumptions are persisted in the experiment configuration
and included in the configuration fingerprint. They cannot be modified after
registration.

### Verification

- Cost parameters match the Stage 3X authorization package.
- No discrepancy between documentation, database, and implementation.
- All values are present in the example registration payload.

Status: VERIFIED.
