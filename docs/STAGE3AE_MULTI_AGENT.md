# Stage 3AE — Multi-Agent Trading Platform

This stage adds a working multi-strategy DEMO trading layer on top of the
existing Nobitex adapter and research platform. LIVE execution remains disabled
by default.

## What is implemented

- Code-based strategy directory (`backend/strategies/` and `backend/app/strategies/`).
- `StrategyBase` helper with metadata, version, capabilities, lifecycle and source fingerprint.
- Filesystem discovery and registration in a dedicated `trading_registry`
  (research baselines are untouched).
- Multiple concurrent DEMO bot instances, each with its own strategy, risk
  configuration and virtual portfolio attribution (`trading_positions.bot_id`).
- Centralized `ExecutionService` (DEMO simulated, LIVE gated).
- Per-instance risk configuration with manual override precedence, persisted on
  the bot and snapshotted onto each order (`risk_config_snapshot`).
- Structured `trading_events` log with correlation IDs and JSONL export.
- News and fundamental intelligence agents with a structured output contract,
  advisory-only, consumable by strategies.
- Dashboard panels for bots, performance comparison, orders, positions and
  intelligence.
- Startup recovery for bots left in `RUNNING` state.

## Write a strategy in Python

Create a module in `backend/strategies/`, for example `my_strategy.py`:

```python
from dataclasses import dataclass

from app.services.strategy.base import StrategyBase, StrategyMetadata, make_capabilities
from app.services.strategy.contract import DecisionContext, DecisionKind, StrategyDecision


@dataclass
class MyStrategy(StrategyBase):
    metadata = StrategyMetadata(
        name="my_strategy",
        version="1.0.0",
        description="Buy when close crosses above a short SMA.",
    )
    period: int = 10
    capabilities = make_capabilities(
        name="my_strategy",
        version="1.0.0",
        warmup_bars=10,
        outputs={DecisionKind.HOLD, DecisionKind.ENTER_LONG, DecisionKind.EXIT_LONG},
        config_schema={"period": {"expected": int, "minimum": 2, "maximum": 200}},
    )

    def decide(self, context: DecisionContext) -> StrategyDecision:
        if len(context.history) < self.period:
            return StrategyDecision(DecisionKind.HOLD, reason="warming up")
        sma = sum(c.close for c in context.history[-self.period:]) / self.period
        if context.position is None and context.bar.close > sma:
            return StrategyDecision(DecisionKind.ENTER_LONG, reason="above SMA")
        if context.position is not None and context.bar.close < sma:
            return StrategyDecision(DecisionKind.EXIT_LONG, reason="below SMA")
        return StrategyDecision(DecisionKind.HOLD, reason="no signal")
```

Strategies return decisions; they never place orders. The risk manager and
execution service own that boundary.

## Register / discover

Strategies are discovered automatically at application startup by scanning
`strategies/`, `backend/strategies/`, `app/strategies/` and
`backend/app/strategies/`. Discovery can also be triggered explicitly:

```python
from app.services.strategy.loader import discover_strategies, trading_registry

report = discover_strategies()
print(report.loaded, report.errors)
print(trading_registry.names())
```

Import errors are reported in `LoadReport.errors` and do not crash the process.

## Run multiple strategies in DEMO

```bash
curl -X POST localhost:8000/api/v1/trading/bots \
  -H 'content-type: application/json' \
  -d '{
    "account_id": "main",
    "mode": "DEMO",
    "symbol": "BTCUSDT",
    "timeframe": "5m",
    "strategy_name": "donchian_agent",
    "risk_config": {"max_capital_allocation": "200", "stop_loss_pct": "1.5"}
  }'

curl -X POST localhost:8000/api/v1/trading/bots/{bot_id}/start
```

Repeat with `ma_trend_agent`, `mean_reversion_agent` or
`intelligence_aware_agent`. `POST /api/v1/trading/bots/start-all-demo` starts
every DEMO bot in one call.

## Risk settings

Each bot has an independent `risk_config`. Fields include position sizing,
maximum position/capital, simultaneous positions, stop-loss, take-profit,
risk/reward, trailing stop, daily loss, drawdown, consecutive losses, order
frequency, cooldown and exposure caps.

Manual overrides are applied with:

```bash
curl -X POST localhost:8000/api/v1/trading/bots/{bot_id}/risk \
  -H 'content-type: application/json' \
  -d '{"stop_loss_pct": "1.5", "max_simultaneous_positions": 2}'
```

Overrides are persisted on the bot and copied onto each order as a snapshot, so
historical trades retain the risk settings they ran under.

## Inspect and export decisions

- `GET /api/v1/trading/events?bot_id=...` — structured event stream.
- `GET /api/v1/trading/events/export?bot_id=...` — JSONL download.
- `GET /api/v1/trading/performance` — per-bot order count, realized P&L, fees.
- `GET /api/v1/trading/bots/{id}/status` — recent signals and risk state.

Events include `MARKET_DATA`, `STRATEGY_EVALUATION`, `INTELLIGENCE_CONSUMED`,
`RISK_REJECTED`, `ORDER_REQUEST`, `EXCHANGE_RESPONSE`, `ORDER_FILLED`,
`ORDER_SUBMITTED`.

## Intelligence agents

```bash
curl -X POST 'localhost:8000/api/v1/trading/intelligence/run?asset=BTC'
curl 'localhost:8000/api/v1/trading/intelligence?asset=BTC'
```

The news agent fetches configured RSS sources, deduplicates stories, extracts
entities, classifies categories and produces a structured `IntelligenceResult`.
The fundamental agent only reports metrics supplied by its provider and returns
`data_available: false` rather than inventing data.

Strategies declare `input_data={"ohlcv", "news", "fundamental"}` and read the
aggregate from `context.features["intelligence"]`.

## Known limitations

- DEMO fills are full fills at market with configurable fee/slippage; partial
  fills and exchange order-book depth are not simulated yet.
- Live execution is implemented but disabled and not exercised.
- Opposing strategies keep separate virtual positions; no netting is performed,
  which preserves per-strategy attribution but may exceed real spot balance in a
  true shared account.
- Intelligence agents are advisory; no automatic live order generation.
- Dashboard is functional but intentionally plain.
