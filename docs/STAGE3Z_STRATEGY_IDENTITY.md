# Stage 3Z — Strategy Identity Verification

## Strategy: `donchian_breakout`

### Source file

`backend/app/services/backtest/baselines.py`

### Source identity (SHA-256 of module)

Verified at runtime by `strategy_identity()` (imports and all). The SHA-256 hash is
computed on the module's compiled code at registration time and stored in the
`ExperimentRecord.strategy_identity`. This hash is immutable and provides
traceability for later experiments.

### Parameters (canonical decimal strings)

| Parameter | Value |
| --- | --- |
| `lookback` | `"20"` |
| `exit_lookback` | `"10"` |
| `stop_fraction` | `"0.02"` |
| `target_multiple` | `"2"` |
| `risk_fraction` | `"0.01"` |

All parameters are frozen as canonical decimal strings in the configuration
fingerprint. They arrive unchanged via the experiment definition and are stored
in `ExperimentRecord.configuration` and `ExperimentRecord.configuration_fingerprint`.

### Capabilities

| Capability | Value |
| --- | --- |
| `mode` | `research` |
| `allow_short` | `false` |

### Fingerprint stability

The configuration fingerprint is computed from sorted JSON of the parameters,
ensuring deterministic transport. Canonical strings (not JSON numbers) make the
hash stable across transports.

### Verification

- Strategy module is present and importable.
- `strategy_identity()` returns a stable SHA-256 hash.
- All parameter strings are canonical (not JSON numbers).
- No parameter modifications are allowed after registration.

Status: VERIFIED.
