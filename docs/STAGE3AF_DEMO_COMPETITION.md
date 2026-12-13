# Stage 3AF — Continuous DEMO Competition

Operational guide and acceptance record for running three strategies side by
side on Nobitex `BTCUSDT` in DEMO mode.

**Scope and safety**

- DEMO only. No real orders, transfers, withdrawals, leverage or LIVE routing.
  LIVE remains disabled unless `LIVE_TRADING_ENABLED` and a per-bot
  `live_enabled` flag are both set; this stage never sets them.
- The three strategies (`donchian_breakout`, `ma_trend`, `mean_reversion`)
  share the same market, timeframe and fee/slippage model, and each has its own
  persisted configuration, independent virtual portfolio and equal starting
  capital.
- Intelligence is advisory only. It cannot place orders and is not allowed to
  bypass risk checks or risk-change approval.

## 1. Prerequisites

Postgres and Redis from the repository compose file:

```bash
docker compose up -d postgres redis
cd backend
DATABASE_URL='postgresql+asyncpg://btcbot:btcbot@localhost:5432/btcbot' \
  ../.venv/bin/alembic upgrade head
```

Do not use the repository default port `5433` here if another local database
already owns it; the explicit `DATABASE_URL` above targets the compose Postgres
on `5432`.

## 2. Start the backend

```bash
cd backend
DATABASE_URL='postgresql+asyncpg://btcbot:btcbot@localhost:5432/btcbot' \
SCHEDULER_ENABLED=false \
  ../.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8010
```

Port `8000` is often occupied by unrelated local services; use another free port
and keep the frontend proxy pointed at it.

## 3. Start the dashboard

```bash
cd frontend
VITE_PROXY_TARGET=http://127.0.0.1:8010 npm run dev -- --port 3001
```

Open `http://127.0.0.1:3001/trading`.

## 4. Create and run the three bots

The competition script is idempotent (fixed bot ids). It only creates or
reuses existing DEMO bots, never enables LIVE, and keeps the stored
configuration of a bot it reuses.

```bash
.venv/bin/python scripts/stage3af_competition.py create --base http://127.0.0.1:8010
.venv/bin/python scripts/stage3af_competition.py start  --base http://127.0.0.1:8010
.venv/bin/python scripts/stage3af_competition.py status --base http://127.0.0.1:8010
.venv/bin/python scripts/stage3af_competition.py stop   --base http://127.0.0.1:8010
```

| Bot | Strategy | Market | Timeframe | Capital | Account |
| --- | --- | --- | --- | --- | --- |
| `comp_donchian` | `donchian_breakout` | BTCUSDT | 1h | 1000 | `competition` |
| `comp_ma_trend` | `ma_trend` | BTCUSDT | 1h | 1000 | `competition` |
| `comp_mean_reversion` | `mean_reversion` | BTCUSDT | 1h | 1000 | `competition` |

Common risk/execution assumptions: 1% risk per trade, max 250 quote per trade,
max 500 allocated, 30 daily-loss halt, 50 drawdown halt, 2% stop, 4% target,
180s stale-data limit; taker 0.25%, maker 0.15%, 5 bps slippage, 2 bps
simulated spread, partial fills enabled.

## 5. What each decision records

Every closed candle produces one `STRATEGY_EVALUATION` event per bot with:

- market identity (`symbol`, `timeframe`, `price_source`);
- candle open/close time and OHLCV, marked `is_closed: true`;
- order-book snapshot (best bid/ask/last) used for the simulation;
- strategy decision, side, reason, stop/target;
- feature snapshot, position, equity, warm-up state;
- intelligence summary plus consumed observation refs (agent, fingerprint,
  source URL, observed time);
- simulated-execution assumptions are carried by the execution config and fill
  events.

Only closed candles are evaluated. The exchange's still-forming final bar is
discarded before features or decisions are computed.

## 6. Evidence export

Download the full JSONL stream from the dashboard (**Export JSONL**) or:

```bash
curl -sS 'http://127.0.0.1:8010/api/v1/trading/events/export?symbol=BTCUSDT' \
  -o trading-events.jsonl
```

The export is self-contained: it includes `BTCUSDT` trading events **and**
`BTC` intelligence observations, one JSON object per line, oldest first. It is
open-ended (no fixed event-count cap).

## 7. Restart and recovery

The backend persists:

- bot status and strategy state (`last_evaluated_bar`, acted bars, strategy
  state), risk config, execution config and initial capital;
- virtual balances, open positions, pending/partially-filled orders and events;
- deduplicated intelligence observations with source URLs and timestamps.

A graceful `SIGTERM` marks running bots `STOPPING` (not `STOPPED`), and startup
recovery resumes both `RUNNING` and `STOPPING` DEMO bots. An explicit
operator stop/emergency stop stays `STOPPED`. Recovery rehydrates positions and
allocation idempotently, and order submission is keyed by
`client_order_id`, so a restart cannot double-submit or double-fill an order.

## 8. Acceptance evidence (2026-12-09)

Measured against the local Postgres deployment and the live Nobitex public API:

- Three bots created and started together; all `RUNNING` / `HEALTHY`, equal
  equity `1000`, identical closed-candle identity and snapshot.
- Closed-candle fix verified in the live event payloads (`is_closed: true`,
  `2026-12-09T04:30:00Z` bar consumed by all three bots).
- Graceful restart: crash-style and `SIGTERM` restarts both recovered all three
  bots to `RUNNING`; event count stayed `29`, with exactly three evaluations
  for the `04:30` bar (no duplicate decision for the same bar).
- JSONL export: `29` lines = `8` `BTCUSDT` + `21` `BTC` intelligence
  observation rows; HTTP 200.
- Dashboard verified in headless Chromium: three bots, statuses, capital,
  equity, P&L, fees, positions/orders, benchmark, decisions, intelligence,
  JSONL link; Start-all / Stop-all / Emergency / Resume exercised with zero
  console or page errors.
- Buy-and-hold benchmark computed separately from observed candles with fees
  (`net = -4.81`, `return = -0.48%`) and `orders_placed = 0`.

**Truthfulness note:** at the time of this record the strategies emitted
`HOLD` (`no breakout`, `no trend change`, `within band`) and the competition had
not run for seven days. No trade counts, win rates or strategy superiority are
claimed. Deterministic order/fill/partial-fill/expiry/cancel paths are covered
by the automated tests (`backend/tests/test_stage3af_hardening.py`) rather than
invented production fills.

## 9. Known limitations

- Each runner polls the public Nobitex REST API independently; there is no
  shared feed process. The observed candles and snapshots matched across bots,
  but request volume scales with the number of bots.
- Simulated fills use observed best bid/ask and depth with explicit fees,
  slippage and partial-fill assumptions; they do not reproduce exchange
  matching, latency or queue position.
- Daily-loss accounting resets when the UTC date changes or the process is
  restarted. A daily-loss halt stays latched until an operator resumes the bot.
- Expiry is simulated from a TTL; no exchange-side GTD/GTC semantics exist.
- Stop/target brackets are evaluated on each snapshot and the last traded
  price, not on historical tick wicks.

## 10. Tests

```bash
cd backend
../.venv/bin/python -m pytest tests/test_stage3af_hardening.py \
  tests/test_demo_executor.py tests/test_trading_api.py tests/test_trading_risk.py \
  -q -p no:cacheprovider -o addopts=""

cd ../frontend
npm run lint
npm run test
```

## 11. Stage 3AG follow-up

The apparent "no trades" investigation is recorded in
[`STAGE3AG_PIPELINE_DIAGNOSIS.md`](./STAGE3AG_PIPELINE_DIAGNOSIS.md). Two
findings changed this stage's assumptions:

- The pipeline did execute DEMO BUYs (see the 2026-12-13 05:49 fills above).
  Most HOLD bars were genuine "no signal" outcomes, not an entry gate.
- A real bug in the strategy-exit guard (`_bar_acted_key` was used as a
  boolean) silently blocked every strategy-driven SELL; only stop/target
  brackets could close a position. Stage 3AG fixes this and adds a
  per-evaluation `last_pipeline_outcome` diagnostic plus `SIGNAL_OUTCOME`
  events, covered by `backend/tests/test_stage3ag_pipeline.py`.
