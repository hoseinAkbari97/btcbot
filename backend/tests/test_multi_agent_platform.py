from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.models.trading import (
    BotMode,
    BotStatus,
    OrderSide,
    TradingBotInstance,
    TradingEvent,
    TradingOrder,
    TradingPosition,
)
from app.services.intelligence.base import IntelligenceBus, IntelligenceResult
from app.services.intelligence.fundamental import FundamentalAgent
from app.services.strategy.loader import discover_strategies, trading_registry
from app.services.trading.bot_runner import BotRunner
from app.services.trading.events import EventLogger
from app.services.trading.portfolio import PortfolioManager
from app.services.trading.risk import RiskConfig


def test_code_strategies_are_discovered_and_registered() -> None:
    report = discover_strategies()
    assert not report.errors
    assert {
        "donchian_agent",
        "ma_trend_agent",
        "mean_reversion_agent",
        "intelligence_aware_agent",
    }.issubset(set(trading_registry.names()))
    # Research baseline registry is not polluted.
    from app.services.backtest.registry import default_registry

    assert "donchian_agent" not in default_registry
    assert "donchian_breakout" in default_registry


def test_manual_risk_override_takes_precedence() -> None:
    base = RiskConfig(stop_loss_pct=Decimal("2"), max_simultaneous_positions=1)
    overridden = base.merged_with({"stop_loss_pct": Decimal("1.5"), "max_simultaneous_positions": 3})
    assert overridden.stop_loss_pct == Decimal("1.5")
    assert overridden.max_simultaneous_positions == 3
    ok, reason = overridden.validate_proposed_stop(1.8)
    assert not ok
    assert "stop" in reason


def test_virtual_portfolios_are_isolated_and_account_capacity_enforced() -> None:
    manager = PortfolioManager(account_total_capital=Decimal("100"))
    manager.register("bot-a", "acc", "DEMO", Decimal("60"))
    manager.register("bot-b", "acc", "DEMO", Decimal("60"))
    assert manager.can_allocate("bot-a", Decimal("50"))[0]
    manager.allocate("bot-a", Decimal("50"))
    # bot-a cannot exceed its own allocation
    assert not manager.can_allocate("bot-a", Decimal("20"))[0]
    # shared account still has 50; bot-b can use only 50 of its 60
    assert manager.can_allocate("bot-b", Decimal("50"))[0]
    manager.allocate("bot-b", Decimal("50"))
    assert not manager.can_allocate("bot-b", Decimal("1"))[0]


@pytest.mark.asyncio
async def test_event_logger_writes_structured_event(db_session) -> None:
    logger = EventLogger(db_session)
    await logger.log(
        event_type="DECISION",
        bot_id="bot-x",
        account_id="acc",
        correlation_id="corr-1",
        market="BTCUSDT",
        mode="DEMO",
        strategy_name="donchian_agent",
        strategy_version="1.0.0",
        payload={"reason": "breakout", "price": "100"},
    )
    await db_session.commit()
    result = await db_session.execute(select(TradingEvent))
    event = result.scalars().one()
    assert event.event_type == "DECISION"
    assert event.correlation_id == "corr-1"
    assert json.loads(event.payload or "{}")["reason"] == "breakout"


@pytest.mark.asyncio
async def test_fundamental_agent_does_not_invent_missing_data() -> None:
    agent = FundamentalAgent()
    results = await agent.run("BTC")
    assert len(results) == 1
    result = results[0]
    assert result.agent_id == "fundamental_agent"
    assert result.findings["data_available"] is False
    assert result.confidence <= 0.3
    assert "No reliable fundamental data" in result.uncertainty


def test_intelligence_bus_aggregates_and_feeds_strategy() -> None:
    bus = IntelligenceBus()
    now = datetime.now(UTC)
    bus.publish(
        IntelligenceResult(
            agent_id="news_agent",
            agent_version="1.0.0",
            asset="BTC",
            market="crypto",
            observed_at=now,
            published_at=now,
            source="test",
            source_url=None,
            findings={"title": "ETF approval"},
            sentiment="bullish",
            confidence=0.8,
            relevance_horizon="short",
            evidence=["ETF approval"],
            uncertainty="heuristic",
            data_freshness="live",
        )
    )
    summary = bus.aggregate("BTC")
    assert summary["sentiment"] == "bullish"
    assert summary["confidence"] == 0.8


class _MockAdapter:
    def __init__(self) -> None:
        self.calls = 0

    async def get_orderbook(self, symbol: str) -> dict:
        self.calls += 1
        return {"lastTradePrice": "100.0"}

    async def get_ohlcv(self, symbol: str, resolution: str, **kwargs) -> dict:
        # 60 rising bars, last break above the prior 20-bar high.
        now = int(datetime.now(UTC).timestamp())
        times = [now - (60 - i) * 300 for i in range(60)]
        closes = [100 + i * 0.5 for i in range(59)] + [140.0]
        return {
            "s": "ok",
            "t": times,
            "o": closes,
            "h": [c + 0.1 for c in closes],
            "l": [c - 0.1 for c in closes],
            "c": closes,
            "v": [1.0] * 60,
        }


@pytest.mark.asyncio
async def test_two_agents_run_simultaneously_with_separate_portfolios(db_session) -> None:
    factory = async_sessionmaker(db_session.bind, expire_on_commit=False)
    adapter = _MockAdapter()
    risk = RiskConfig(
        max_quote_per_trade=Decimal("100"),
        max_position_size=Decimal("100"),
        max_capital_allocation=Decimal("500"),
        max_simultaneous_positions=2,
        min_time_between_orders_seconds=0,
        max_order_frequency_per_hour=100,
        min_order_size=Decimal("0.01"),
    )
    runners = []
    for name, strategy in (("bot-a", "donchian_agent"), ("bot-b", "ma_trend_agent")):
        bot = TradingBotInstance(
            id=name,
            account_id="shared",
            mode=BotMode.DEMO,
            status=BotStatus.STOPPED,
            strategy_name=strategy,
            symbol="BTCUSDT",
            timeframe="5m",
            live_enabled=False,
        )
        db_session.add(bot)
    await db_session.commit()

    for name, strategy in (("bot-a", "donchian_agent"), ("bot-b", "ma_trend_agent")):
        runner = BotRunner(
            bot_id=name,
            session_factory=factory,
            account_id="shared",
            mode="DEMO",
            symbol="BTCUSDT",
            timeframe="5m",
            strategy_name=strategy,
            risk_config=risk,
            adapter=adapter,
        )
        BotRunner.register(runner)
        runner.portfolio.register(name, "shared", "DEMO", risk.max_capital_allocation)
        await runner._load_strategy()
        assert runner.strategy_instance is not None, runner.errors
        await runner._tick()
        runners.append(runner)

    orders = (await db_session.execute(select(TradingOrder))).scalars().all()
    assert len(orders) == 2
    assert {o.bot_id for o in orders} == {"bot-a", "bot-b"}
    assert all(o.status.value == "FILLED" for o in orders)

    positions = (await db_session.execute(select(TradingPosition))).scalars().all()
    assert {p.bot_id for p in positions} == {"bot-a", "bot-b"}
    # each runner kept its own position state
    assert all(r._has_position for r in runners)

    events = (await db_session.execute(select(TradingEvent))).scalars().all()
    assert any(e.event_type == "STRATEGY_EVALUATION" for e in events)
    assert any(e.event_type == "ORDER_REQUEST" for e in events)
