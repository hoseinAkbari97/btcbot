# Stage 3Z — Checklist for Decision E

## Backtest execution authorization checklist

Before approving decision E, the owner should verify:

- [ ] Decisions A, B, C, and D have all been explicitly approved.
- [ ] The hypothesis version is valid (v1, from the hypothesis record).
- [ ] The strategy source identity is valid (SHA-256 of the baselines module).
- [ ] The strategy parameters are: lookback=20, exit_lookback=10,
      stop_fraction="0.02", target_multiple="2", risk_fraction="0.01".
- [ ] The dataset fingerprint is `4686678701372973a2a20640e8dc4b4dacc5d03e3381560d79928ea11945d98f` (`3h.1`).
- [ ] The ingestion-batch reference is Source ID `40170187-3205-4609-819e-4b02ad467a7c`,
      ingestion ID `4dc31910-9e3a-44df-b396-ba2f4348c13e`.
- [ ] The measured interval is [2021-01-01T00:00:00Z, 2024-01-01T00:00:00Z).
- [ ] Warm-up is `warmup_bars=0`.
- [ ] Candle limit is `max_candles=26,280`.
- [ ] The gap policy is as approved under decision C.
- [ ] Frozen transaction costs: fee_rate=0.001, spread_rate=0.0002,
      slippage_rate=0.0001, latency_bars=1, cost_scale=1.
- [ ] Execution mode is `RunMode.RESEARCH`.
- [ ] Reserved data exclusion: [2024-07-01T00:00:00Z, 2026-09-01T00:00:00Z) is
      strictly excluded.
- [ ] Approval of A–D does NOT imply approval of E.
- [ ] No backtest, validation, or OOS will run unless E is approved.

## Owner response options

- [ ] E1: Authorize exactly one run with max_candles=26280, warmup_bars=0.
- [ ] E2: Authorize a modified run (changes: ______).
- [ ] E3: Do not authorize execution.

Status: CHECKLIST COMPLETE.
