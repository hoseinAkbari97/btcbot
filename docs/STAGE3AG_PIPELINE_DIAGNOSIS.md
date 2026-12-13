# Stage 3AG — Strategy → Execution Pipeline Diagnosis (DEMO)

Operational and acceptance record for diagnosing why the three DEMO
strategies appeared to place no trades, and for proving that the complete
`strategy → risk → execution → database` pipeline handles both BUY and SELL.

**Scope and safety**

- DEMO only. No real orders, transfers, withdrawals, leverage or LIVE routing.
  `LIVE_TRADING_ENABLED` and per-bot `live_enabled` remain `false`.
- No risk limits, strategy thresholds or capital settings were loosened to
  force trades. The only behaviour change is a bug fix in the exit guard.
- No datasets or volumes were deleted; the unrelated `konkoor` stack was not
  touched. Verification used alternate host ports (`15432`/`16379`) because
  `konkoor` occupies `5432`/`6379`.

## 1. What was actually happening

The pipeline was **not** blocked at entry. The persistent DEMO book already
contained filled BUY orders from the competition run on 2026-12-13 05:49 UTC
for `comp_donchian` and `comp_ma_trend`, with matching positions, fills,
brackets and `POSITION_OPENED` events. `comp_mean_reversion` correctly emitted
`HOLD` (`within band`).

Three things made the system look idle or broken:

1. **A real exit bug.** `BotRunner._close_position` used
   `self._bar_acted_key(...)` directly as a boolean. That helper returns a
   non-empty string (`"<bar>:SELL"`), so the condition was always truthy and
   every **strategy-driven** exit was skipped with no error. Only protective
   bracket exits (stop-loss / take-profit) could ever close a position. This is
   fixed by testing membership in `_acted_bars`.
2. **Evaluation cadence.** `_evaluate` runs at most once per **closed** bar.
   On the `1h` competition a short observation window can contain a single
   decision. Donchian requires a close above the prior 20-bar high, MA Trend
   requires `SMA(5) > SMA(20)`, and Mean Reversion requires a `-1.5%` deviation.
   A HOLD bar is expected, not a failure.
3. **Silent gates.** A `SELL` decision with no open position, a quantity below
   the exchange minimum, and risk/portfolio blocks did not all produce one
   consolidated explanation. They now do (Section 3).

## 2. Per-strategy diagnosis

| Strategy | Entry condition | Exit condition | Observed 2026-12-13 04:30 bar | Verdict |
|---|---|---|---|---|
| `donchian_breakout` | close > prior 20-bar high | close < prior 20-bar low | `enter_long` — `breakout above 48273.03` (close 48435.99) | Correct; BUY filled. Exit path was dead due to the bug, now fixed. |
| `ma_trend` | `SMA(5) > SMA(20)` on a state change | reverse cross | `enter_long` — `fast above slow` (48019.82 > 47904.94) | Correct; BUY filled. |
| `mean_reversion` | deviation from `SMA(20)` ≤ `-1.5%` | return to band | `HOLD` — `within band` (deviation +1.1086%) | Correct; no trade expected. |

The strategies were not starved of data: the runner had 60+ closed bars, a
fresh order book (`lastUpdate` is milliseconds and current), and a price near
48 425 USDT.

## 3. Diagnostics added (non-spammy)

`BotRunner` now keeps `last_pipeline_outcome` describing the last evaluation's
path. It is exposed by:

- `GET /api/v1/trading/bots/{bot_id}/status` → `last_pipeline_outcome`
- `GET /api/v1/trading/bots/{bot_id}/health` → `health.last_pipeline_outcome`
- one `SIGNAL_OUTCOME` event per **actionable** decision (never for HOLD bars)
- the dashboard "Recent trade or risk events" list, which now includes
  `SIGNAL_OUTCOME`

Shape:

```json
{
  "candle": "2026-12-13T04:30:00+00:00",
  "decision": "enter_long",
  "side": "BUY",
  "actionable": true,
  "stage": "execution",
  "outcome": "acted",
  "reason": "order filled",
  "order_id": "ord_...",
  "client_order_id": "...",
  "order_status": "FILLED",
  "quantity": "0.0051",
  "quote_amount": "247.0",
  "filled_quantity": "0.0051"
}
```

- `stage`: `decision`, `precheck`, `sizing`, `risk`, `execution`
- `outcome`: `hold`, `pending`, `acted`, `skipped`, `blocked`, `rejected`

HOLD bars remain one `STRATEGY_EVALUATION` event, exactly as before. The new
event is emitted only when the strategy asks to enter or exit, so a bar with no
signal does not add rate-limited noise to the scheduler.

## 4. Deterministic tests

`backend/tests/test_stage3ag_pipeline.py` drives the **real** runner path
(`_tick` → strategy → risk → `ExecutionService` → `DemoExecutor` → DB) with a
scripted order book and closed candles; nothing in the engine is mocked.

| Test | Proves |
|---|---|
| `test_donchian_buy_and_strategy_sell_round_trip_through_real_engine` | Breakout produces a FILLED BUY and open position; breakdown produces a FILLED strategy SELL, `TRADE_CLOSED`, `exit_reason=strategy_exit`, two simulated fills, and one `SIGNAL_OUTCOME` per side. |
| `test_hold_bar_emits_no_signal_outcome` | A HOLD bar emits exactly one `STRATEGY_EVALUATION` and **zero** `SIGNAL_OUTCOME` events. |
| `test_sizing_gate_is_recorded_when_order_would_be_too_small` | A below-minimum order is `skipped` at stage `sizing` with the exact reason and no DB order. |
| `test_two_demo_bots_keep_independent_portfolios` | Entering/closing one bot never changes another bot's allocation, realized P&L, orders or positions. |

Run from the repository root:

```bash
.venv/bin/python -m pytest backend/tests/test_stage3ag_pipeline.py -q
.venv/bin/python -m pytest backend/tests/test_stage3af_hardening.py \
  backend/tests/test_demo_executor.py backend/tests/test_strategy_architecture.py \
  backend/tests/test_trading_risk.py backend/tests/test_backtest_risk.py \
  backend/tests/test_provenance_strategy.py -q
```

Result: **4** new pipeline tests and **93** related suite tests pass (97 total).
`backend/tests/test_trading_api.py` needs a reachable Postgres
(`DATABASE_URL=... SCHEDULER_ENABLED=false`); when the whole file runs in one
process the second and later `TestClient` lifespans can hit a pre-existing
`anyio`/`asyncpg` "Future attached to a different loop" teardown artifact.
Both affected tests (`test_live_mode_requires_activation`,
`test_risk_changes_require_explicit_approval`) pass individually and neither
touches the changed code.

## 5. DEMO execution evidence

Two independent layers of evidence were captured.

### 5.1 Live competition bots (real Nobitex market)

The `competition` bots auto-resumed after the backend restart on the fixed
build. All three are `RUNNING` / `HEALTHY`, and the newly closed
`2026-12-13T05:30` bar was evaluated with distinct, correct HOLD reasons:

| Bot | Decision | Reason | Position |
|---|---|---|---|
| `comp_donchian` | `hold` | `no breakout` | open long from 05:49 |
| `comp_ma_trend` | `hold` | `no trend change` | open long from 05:49 |
| `comp_mean_reversion` | `hold` | `within band` | none |

These HOLD bars emitted **no** `SIGNAL_OUTCOME` event, confirming the
diagnostics are not spammy. The earlier 05:49 entries remain persisted as real
DEMO fills:

```
 comp_donchian | BUY | MARKET | 0.0051 | FILLED | 48450 | simulated
 comp_ma_trend | BUY | MARKET | 0.0051 | FILLED | 48450 | simulated
```

### 5.2 Deterministic real-DB probe (BUY and SELL)

`scripts/stage3ag_pipeline_probe.py` drives the actual `BotRunner` against the
verification Postgres (account `verification`, bot `verify_pipeline_3ag`) with
a scripted book/candle sequence: a breakout bar, then a breakdown bar. Result:

```
verify_pipeline_3ag: 2 orders
  BUY  MARKET qty=0.7142 filled=0.7142 status=FILLED
  SELL MARKET qty=0.7142 filled=0.7142 status=FILLED
  fills=2 simulated=True
  position closed=True exit_reason=strategy_exit net_pnl=-64.760085
  SIGNAL_OUTCOME events=2
    ... "side": "BUY",  "stage": "execution", "outcome": "acted"
    ... "side": "SELL", "stage": "execution", "outcome": "acted"
```

Persisted rows:

```
 verify_pipeline_3ag | BUY  | FILLED | 0.7142 | 140.1 | simulated
 verify_pipeline_3ag | SELL | FILLED | 0.7142 |  49.9 | simulated
 pos_b2088b232033    | closed | strategy_exit | net_pnl=-64.760085
```

The deterministic sell is a loss by construction (entry 140, exit 50); it is a
correctness probe, not a profitability claim. It proves the strategy-driven
SELL that the old guard silently blocked now reaches the DEMO simulator and the
database.

## 6. Portfolio independence

Each bot owns a `VirtualPortfolio` keyed by `bot_id` inside the shared
`PORTFOLIO_MANAGER`. Risk sizing uses the bot's own equity and
`max_capital_allocation`; allocation, realized P&L and fees are recorded per
bot. The shared account only enforces a global capacity ceiling. The
`test_two_demo_bots_keep_independent_portfolios` test enters one bot and holds
the other: the first gains allocation, the second stays at `0` with no orders
or positions, and closing the first changes only its own realized P&L.

## 7. Remaining limitations

- One decision per closed bar. The `1h` competition needs several bars before
  an exit signal can appear; a strategy legitimately HOLDs most bars.
- The single-instrument engine is long-only. `ENTER_SHORT` is collapsed to a
  `SELL`, which can only close an existing long. With no position it is now
  recorded as `skipped` (`no open position to exit`) instead of being silent.
- `last_pipeline_outcome` is in-memory and resets on restart; historical outcomes
  are still available as persisted `SIGNAL_OUTCOME` events.
- Event retention follows the existing event table policy; the new event is
  emitted only on actionable decisions to keep volume proportional to trading
  activity rather than scheduler ticks.
- After a backend restart `last_pipeline_outcome` stays empty until the next
  closed bar is evaluated; the persisted `STRATEGY_EVALUATION` /
  `SIGNAL_OUTCOME` events remain the historical record.
- Running the API test module against the same database as a live backend
  creates throwaway bots per run (`t*` accounts) and its shutdown can write
  `STOPPING` over a live bot's status. Clean up those rows and restart the
  backend afterwards; the verification stack was normalized this way (all
  non-competition bots `STOPPED`, every `live_enabled` reset to `false`).

## 8. Operations

```bash
# Postgres/Redis on alternate host ports (konkoor owns 5432/6379)
docker compose -f docker-compose.yml -f /tmp/opencode/btcbot-audit/compose.override.yml \
  up -d postgres redis backend

# Create/start the three DEMO bots and inspect them
python scripts/stage3af_competition.py setup
python scripts/stage3af_competition.py status

# Per-bot pipeline explanation
curl -s localhost:8000/api/v1/trading/bots/comp_donchian/status | jq '.last_pipeline_outcome'
```
