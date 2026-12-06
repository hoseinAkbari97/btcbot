# Stage 3Z — Mode Verification

## Proposed mode

`mode: "research"`

## Mode properties

| Property | Value |
| --- | --- |
| Mode | `research` |
| `allow_short` | `false` |
| `latency_bars` | `1` |
| `cost_scale` | `1` |

## Mode implications

- The experiment runs in research mode, which means no paper trading or live
  trading is involved.
- The strategy is evaluated on historical data only.
- No exchange connectivity is used.
- No order submission occurs.

## Verification

- Mode is persisted in the experiment configuration.
- Mode cannot be changed after registration.
- Mode is included in the configuration fingerprint.

Status: VERIFIED (configuration only; no execution).
