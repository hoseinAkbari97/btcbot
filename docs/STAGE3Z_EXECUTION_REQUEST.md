# Stage 3Z — Execution Request Specification

## Future execution request (for reference only, not approval)

If the owner approves E (backtest execution), the following specification
must be used exactly:

### Exact hypothesis version

The version number returned by the hypothesis record creation (e.g., `1`).

### Exact strategy source identity

SHA-256 of the `donchian_breakout` strategy module at registration time.

### Exact strategy parameters

`lookback=20`, `exit_lookback=10`, `stop_fraction="0.02"`,
`target_multiple="2"`, `risk_fraction="0.01"` (as canonical decimal strings).

### Exact dataset and ingestion-batch fingerprint

- Dataset fingerprint: `4686678701372973a2a20640e8dc4b4dacc5d03e3381560d79928ea11945d98f` (`3h.1`).
- Ingestion-batch reference: Source ID `40170187-3205-4609-819e-4b02ad467a7c`,
  ingestion ID `4dc31910-9e3a-44df-b396-ba2f4348c13e`.

### Exact interval and warm-up

- Measured interval: `[2021-01-01T00:00:00Z, 2024-01-01T00:00:00Z)`.
- Warm-up: `warmup_bars=0`.

### Exact candle limit and selected candle count

- Candle limit: `max_candles=26,280`.
- Selected candle count: 26,266 (14 missing).

### Exact gap policy

Option B as approved under C (if C is approved).

### Exact frozen transaction costs

fee_rate=0.001, spread_rate=0.0002, slippage_rate=0.0001, latency_bars=1,
cost_scale=1.

### Exact execution mode and limits

- Execution mode: `RunMode.RESEARCH`.
- Reserved data exclusion: `[2024-07-01T00:00:00Z, 2026-09-01T00:00:00Z)` strictly excluded.
- Single run only, no replay, no batch, no comparison.

### Approval independence

Approval of A–D does **not** imply approval of E. E is a separate, explicit
owner decision.

Status: SPECIFICATION ONLY — no execution authorized.
