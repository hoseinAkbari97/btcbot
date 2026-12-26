# BTC Quant Platform

A research-first BTC/USDT market-data and strategy platform. It ingests public
exchange candles, validates and stores them in PostgreSQL, exposes a REST/WebSocket
API, renders a trading-terminal dashboard, and runs a **DEMO-only** competition in
which several strategies trade side by side with simulated orders and independent
virtual portfolios.

There is **no LIVE trading** in this repository. LIVE is refused unless
`LIVE_TRADING_ENABLED=true` *and* the individual bot has `live_enabled` set; the
defaults never do. DEMO bots place no real orders, use no exchange API keys, and
the project makes no profitability claim.

---

## 1. Prerequisites

- Docker and Docker Compose (easiest path), **or**
- Python 3.12+ with [uv](https://docs.astral.sh/uv/), Node.js 22+, and a running
  PostgreSQL 16 + Redis 7 for local development
- Outbound HTTPS to the public market-data endpoints (Kraken/Binance for candles,
  Nobitex for DEMO trading). No credentials are needed.

---

## 2. Quick start with Docker

From the repository root:

```bash
# Build and start Postgres, Redis, backend and frontend
docker compose up --build
```

In a second terminal, apply migrations and download initial candles:

```bash
make migrate    # alembic upgrade head
make ingest     # 7 days of BTCUSDT candles for 5m,15m,1h,4h,1d
```

Then open:

| What | URL |
| --- | --- |
| Chart / research terminal | <http://localhost:3000> |
| DEMO trading competition dashboard | <http://localhost:3000/trading> |
| Experiments, validation, hypotheses | <http://localhost:3000/experiments>, `/validation`, `/hypotheses` |
| Backend API | <http://localhost:8000> |
| Interactive API docs (Swagger) | <http://localhost:8000/docs> |
| Health check | <http://localhost:8000/health> |

Useful commands:

```bash
make logs       # follow all container logs
make test       # backend pytest suite in the backend container
make down       # stop everything (data volumes are kept)
```

---

## 3. Local development (without the frontend/backend containers)

Start only the dependencies:

```bash
docker compose up -d postgres redis
```

### Backend

```bash
# Install the backend plus dev tools into .venv (once)
uv sync --extra dev

# Apply migrations (compose Postgres is published on 5432)
cd backend
DATABASE_URL='postgresql+asyncpg://btcbot:btcbot@localhost:5432/btcbot' \
  ../.venv/bin/alembic upgrade head

# Start the API. Port 8000 is often taken by other local services,
# so this example uses 8010.
DATABASE_URL='postgresql+asyncpg://btcbot:btcbot@localhost:5432/btcbot' \
SCHEDULER_ENABLED=false \
  ../.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8010 --reload
```

> Without `DATABASE_URL`, settings default to port **5433**. Point it at whichever
> Postgres instance holds the `btcbot` database.

### Frontend

```bash
cd frontend
npm ci
# Point the dev-server proxy at the backend port chosen above.
VITE_PROXY_TARGET=http://127.0.0.1:8010 npm run dev -- --port 3001
```

Open <http://127.0.0.1:3001>. Without `VITE_PROXY_TARGET` the proxy falls back to
`http://127.0.0.1:8000`.

---

## 4. How to see the output

### Dashboard

| Route | Shows |
| --- | --- |
| `/` | Candlestick + volume chart, symbol/timeframe selector, API/DB/Redis status, live-feed indicator |
| `/trading` | The DEMO competition: agents and their status, buy-and-hold benchmark, recent decisions, positions, orders, trade/risk events, advisory intelligence, per-agent inspector, and a create-agent form |
| `/experiments`, `/experiments/compare`, `/experiments/:id` | Backtest experiments and side-by-side comparison |
| `/validation` | Strategy validation runs |
| `/hypotheses` | Hypothesis research results |

On `/trading` you can start/stop agents, **Export JSONL** of every recorded
event, and inspect why a strategy did or did not act.

### REST API

```bash
# Liveness
curl -sS http://127.0.0.1:8010/health
# {"status":"ok"}

# Service + database + Redis status
curl -sS http://127.0.0.1:8010/api/v1/system/status

# Stored candles
curl -sS 'http://127.0.0.1:8010/api/v1/candles?symbol=BTCUSDT&timeframe=1h&limit=10'

# DEMO agents, their state and virtual portfolios
curl -sS http://127.0.0.1:8010/api/v1/trading/bots
curl -sS http://127.0.0.1:8010/api/v1/trading/performance
curl -sS http://127.0.0.1:8010/api/v1/trading/benchmark
curl -sS 'http://127.0.0.1:8010/api/v1/trading/positions?symbol=BTCUSDT'
curl -sS 'http://127.0.0.1:8010/api/v1/trading/events?limit=20'

# Full event history as self-contained JSONL (trading events + intelligence)
curl -sS 'http://127.0.0.1:8010/api/v1/trading/events/export?symbol=BTCUSDT' \
  -o trading-events.jsonl
```

API docs listing every route and schema are at `/docs` (Swagger) or `/redoc`.

### Backtest output (research CLI)

Candles must exist first. The command prints one JSON object per strategy with
metrics, exit reasons, risk violations, and the saved run id:

```bash
# Download data
cd backend
DATABASE_URL='postgresql+asyncpg://btcbot:btcbot@localhost:5432/btcbot' \
  ../.venv/bin/python -m app.cli ingest --symbol BTCUSDT --timeframes 1h --days 30

# Run the baseline strategies over the stored candles
DATABASE_URL='postgresql+asyncpg://btcbot:btcbot@localhost:5432/btcbot' \
  ../.venv/bin/python -m app.cli backtest --symbol BTCUSDT --timeframe 1h \
    --strategies donchian_breakout,ma_trend,mean_reversion --capital 1000

# Print without saving a run
../.venv/bin/python -m app.cli backtest --timeframe 1h --no-save
```

Stored backtest runs are visible on `/experiments`.

### DEMO competition script

The three-agent competition has a repeatable helper (creates or reuses fixed
bot ids; it never enables LIVE):

```bash
.venv/bin/python scripts/stage3af_competition.py create --base http://127.0.0.1:8010
.venv/bin/python scripts/stage3af_competition.py start  --base http://127.0.0.1:8010
.venv/bin/python scripts/stage3af_competition.py status --base http://127.0.0.1:8010
.venv/bin/python scripts/stage3af_competition.py stop   --base http://127.0.0.1:8010
```

Full operational details, recorded evidence, and known limitations are in
[`docs/STAGE3AF_DEMO_COMPETITION.md`](docs/STAGE3AF_DEMO_COMPETITION.md).

---

## 5. Tests and checks

```bash
# Backend tests (from backend/; requires the Postgres test database)
cd backend && ../.venv/bin/python -m pytest -q

# Lint
.venv/bin/ruff check backend/app backend/tests
.venv/bin/mypy backend/app

# Frontend typecheck and tests
cd frontend && npm run lint && npm run test
```

Docker equivalents: `make test`, `make lint`, `make format`.

---

## 6. Data locations

```text
data/raw/<provider>/<symbol>/<timeframe>/YYYY/MM/DD/*.json
data/parquet/symbol=<symbol>/timeframe=<tf>/year=YYYY/month=MM/*.parquet
```

A background scheduler keeps stored candles current when `SCHEDULER_ENABLED=true`.
Only closed candles are evaluated by strategies; the still-forming bar is discarded.

---

## 7. Safety and status

- DEMO execution only: simulated fills, fees, spread, and slippage. No real orders,
  no transfers, no leverage, no API-key handling in the current flow.
- Intelligence/news input is advisory only; it cannot place orders or bypass risk checks.
- Changing a bot's risk configuration requires explicit approval.
- Results are reported as measured. No profitability is claimed.

The current research milestone is **Stage 3AW**: the Stage 3AS isolated
evaluation harness was re-frozen after remediating all five Stage 3AV
trust-boundary findings (forged configuration identity, embedded artifact
configuration validation, canonical semantic trade identity, derived period
membership, and execution-event reconciliation). Historical evaluation remains
**strictly prohibited** and the independent re-audit of the re-frozen harness
is required next. No historical OHLCV rows were accessed, no candidate
evaluation or backtest was run, and quarantine/untouched-test data were not
accessed. See
[`docs/STAGE3AW_REFREEZE_DECISION.md`](docs/STAGE3AW_REFREEZE_DECISION.md) and
[`docs/research/stage3aw/remediation_manifest.json`](docs/research/stage3aw/remediation_manifest.json).

Earlier, the Stage 2J Candidate B and D feasibility census recorded both
candidates as `FEASIBILITY FAIL — INSUFFICIENT OPPORTUNITIES` under the frozen
Stage 2E v2 rules; see `docs/research/stage2j/` and `FREEZE_MANIFEST.json`.

For more detail:

- [`docs/OPERATIONS.md`](docs/OPERATIONS.md) — deployment and troubleshooting
- [`URL_CATALOG.md`](URL_CATALOG.md) — every frontend route, API route, and outbound URL
- [`SESSION_NOTES.md`](SESSION_NOTES.md) — chronological implementation record
- [`btc_quant_trading_project.md`](btc_quant_trading_project.md) — project specification
- [`docs/STAGE3AF_DEMO_COMPETITION.md`](docs/STAGE3AF_DEMO_COMPETITION.md) — DEMO competition runbook
- [`docs/STAGE3AW_REFREEZE_DECISION.md`](docs/STAGE3AW_REFREEZE_DECISION.md) — Stage 3AW harness re-freeze decision and provenance
- [`docs/STAGE3AW_TRUST_BOUNDARY_DESIGN.md`](docs/STAGE3AW_TRUST_BOUNDARY_DESIGN.md) — unified evaluation trust-boundary pipeline
