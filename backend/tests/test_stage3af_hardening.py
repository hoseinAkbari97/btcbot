from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.models.trading import (
    BotMode,
    BotStatus,
    OrderSide,
    OrderStatus,
    TradingBotInstance,
    TradingEvent,
    TradingFill,
    TradingOrder,
    TradingPosition,
)
from app.services.intelligence.base import IntelligenceBus, IntelligenceResult
from app.services.intelligence.store import load_recent_observations, record_observation
from app.services.strategy.loader import discover_strategies
from app.services.trading.benchmark import BenchmarkBar, buy_and_hold
from app.services.trading.bot_runner import BotRunner, stop_all_runners
from app.services.trading.demo_executor import DemoExecutor
from app.services.trading.risk import RiskConfig
from app.services.trading.simulation import ExecutionSimConfig, OrderBook

ZERO = Decimal("0")


def _book(bid: str = "99", ask: str = "101", last: str = "100") -> OrderBook:
    return OrderBook.from_nobitex(
        {
            "status": "ok",
            "lastTradePrice": last,
            "bids": [[bid, "1"]],
            "asks": [[ask, "1"]],
        }
    )


# --------------------------------------------------------------- simulator


@pytest.mark.asyncio
async def test_market_order_applies_spread_slippage_and_taker_fee(db_session):
    ex = DemoExecutor(
        db_session,
        config=ExecutionSimConfig(
            taker_fee_rate=Decimal("0.002"),
            slippage_bps=Decimal("10"),
            spread_bps=Decimal("2"),
        ),
    )
    result = await ex.submit_market_order(
        account_id="acc",
        bot_id=None,
        symbol="BTCUSDT",
        side=OrderSide.BUY,
        quantity=Decimal("0.1"),
        market_price=Decimal("100"),
        client_order_id="m1",
    )
    await db_session.commit()
    assert result.order.status == OrderStatus.FILLED
    assert result.average_price > Decimal("100")
    assert result.fee_role == "taker"
    assert result.fee > 0
    assert result.order.slippage > 0


@pytest.mark.asyncio
async def test_limit_order_rests_then_fills_at_limit_with_maker_fee(db_session):
    config = ExecutionSimConfig(taker_fee_rate=Decimal("0.002"), maker_fee_rate=Decimal("0.001"))
    ex = DemoExecutor(db_session, config=config)
    result = await ex.submit_limit_order(
        account_id="acc",
        bot_id=None,
        symbol="BTCUSDT",
        side=OrderSide.BUY,
        quantity=Decimal("0.1"),
        limit_price=Decimal("100"),
        reference_price=Decimal("101"),
        client_order_id="l1",
        orderbook=_book(bid="99", ask="101"),
    )
    await db_session.commit()
    assert result.order.status == OrderStatus.SUBMITTED
    assert result.filled_quantity == ZERO

    fills = await ex.process_open_orders(bot_id=None, orderbook=_book(bid="99", ask="99.5"))
    await db_session.commit()
    assert len(fills) == 1
    assert fills[0].order.status == OrderStatus.FILLED
    assert fills[0].average_price == Decimal("100")
    assert fills[0].fee_role == "maker"


@pytest.mark.asyncio
async def test_limit_order_expires_unfilled(db_session):
    ex = DemoExecutor(db_session)
    result = await ex.submit_limit_order(
        account_id="acc",
        bot_id=None,
        symbol="BTCUSDT",
        side=OrderSide.BUY,
        quantity=Decimal("0.1"),
        limit_price=Decimal("90"),
        reference_price=Decimal("100"),
        client_order_id="l2",
        orderbook=_book(),
    )
    result.order.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    await db_session.commit()
    updated = await ex.process_open_orders(bot_id=None, orderbook=_book())
    await db_session.commit()
    assert updated[0].order.status == OrderStatus.EXPIRED
    assert updated[0].order.filled_quantity == ZERO


@pytest.mark.asyncio
async def test_partial_fills_complete_across_passes(db_session):
    ex = DemoExecutor(
        db_session,
        config=ExecutionSimConfig(max_fill_fraction=Decimal("0.5")),
    )
    first = await ex.submit_market_order(
        account_id="acc",
        bot_id=None,
        symbol="BTCUSDT",
        side=OrderSide.BUY,
        quantity=Decimal("0.1"),
        market_price=Decimal("100"),
        client_order_id="p1",
    )
    await db_session.commit()
    assert first.order.status == OrderStatus.PARTIALLY_FILLED
    assert first.filled_quantity == Decimal("0.05")

    second = await ex.process_open_orders(bot_id=None, orderbook=_book())
    await db_session.commit()
    assert second[-1].order.status == OrderStatus.FILLED
    assert second[-1].order.filled_quantity == Decimal("0.1")
    fills = (await db_session.execute(select(TradingFill))).scalars().all()
    assert len(fills) == 2


@pytest.mark.asyncio
async def test_order_quantization_and_minimum_constraints(db_session):
    ex = DemoExecutor(db_session)
    result = await ex.submit_market_order(
        account_id="acc",
        bot_id=None,
        symbol="BTCUSDT",
        side=OrderSide.BUY,
        quantity=Decimal("0.00019"),
        market_price=Decimal("50000"),
        client_order_id="q1",
    )
    await db_session.commit()
    assert result.order.quantity == Decimal("0.0001")
    assert result.filled_quantity == Decimal("0.0001")

    rejected = await ex.submit_market_order(
        account_id="acc",
        bot_id=None,
        symbol="BTCUSDT",
        side=OrderSide.BUY,
        quantity=Decimal("0.00001"),
        market_price=Decimal("50000"),
        client_order_id="q2",
    )
    await db_session.commit()
    assert rejected.rejected
    assert rejected.order.status == OrderStatus.REJECTED


@pytest.mark.asyncio
async def test_cancel_resting_order(db_session):
    ex = DemoExecutor(db_session)
    result = await ex.submit_limit_order(
        account_id="acc",
        bot_id=None,
        symbol="BTCUSDT",
        side=OrderSide.BUY,
        quantity=Decimal("0.1"),
        limit_price=Decimal("90"),
        reference_price=Decimal("100"),
        client_order_id="c1",
        orderbook=_book(),
    )
    await db_session.commit()
    canceled = await ex.cancel_order(bot_id=None, client_order_id="c1")
    await db_session.commit()
    assert canceled is not None
    assert canceled.status == OrderStatus.CANCELED
    assert canceled.filled_quantity == ZERO


@pytest.mark.asyncio
async def test_closed_trade_keeps_gross_net_and_fees(db_session):
    ex = DemoExecutor(
        db_session,
        config=ExecutionSimConfig(
            taker_fee_rate=Decimal("0.001"),
            slippage_bps=Decimal("0"),
            spread_bps=Decimal("0"),
        ),
    )
    await ex.submit_market_order(
        account_id="acc",
        bot_id=None,
        symbol="BTCUSDT",
        side=OrderSide.BUY,
        quantity=Decimal("0.1"),
        market_price=Decimal("100"),
        client_order_id="b1",
    )
    await db_session.commit()
    await ex.submit_market_order(
        account_id="acc",
        bot_id=None,
        symbol="BTCUSDT",
        side=OrderSide.SELL,
        quantity=Decimal("0.1"),
        market_price=Decimal("110"),
        client_order_id="s1",
    )
    await db_session.commit()
    pos = (
        await db_session.execute(
            select(TradingPosition).where(TradingPosition.account_id == "acc")
        )
    ).scalar_one()
    assert pos.closed_at is not None
    assert pos.gross_pnl == Decimal("1.000")
    assert pos.net_pnl < pos.gross_pnl
    assert pos.entry_fee > 0
    assert pos.exit_fee > 0
    assert pos.holding_seconds is not None
    assert pos.exit_reason == "strategy_exit"


# ----------------------------------------------------------------- runner


class _MockAdapter:
    def __init__(self, *, last_close_seconds_ago: int = 0, break_after: int | None = None) -> None:
        self.last_close_seconds_ago = last_close_seconds_ago
        self.calls = 0
        self.break_after = break_after

    async def get_orderbook(self, symbol: str) -> dict:
        self.calls += 1
        if self.break_after is not None and self.calls > self.break_after:
            raise RuntimeError("exchange down")
        return {
            "status": "ok",
            "lastTradePrice": "100",
            "bids": [["99.95", "1"]],
            "asks": [["100.05", "1"]],
        }

    async def get_ohlcv(self, symbol: str, resolution: str, **kwargs) -> dict:
        now = int(datetime.now(UTC).timestamp()) - self.last_close_seconds_ago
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


def _risk() -> RiskConfig:
    return RiskConfig(
        risk_per_trade=Decimal("0.02"),
        max_quote_per_trade=Decimal("100"),
        max_position_size=Decimal("1000"),
        max_capital_allocation=Decimal("500"),
        max_simultaneous_positions=1,
        min_time_between_orders_seconds=0,
        max_order_frequency_per_hour=100,
        min_order_size=Decimal("0.01"),
        stale_data_seconds=120,
    )


async def _bot(db_session, bot_id: str, strategy: str = "donchian_breakout") -> TradingBotInstance:
    bot = TradingBotInstance(
        id=bot_id,
        account_id="competition",
        mode=BotMode.DEMO,
        status=BotStatus.STOPPED,
        strategy_name=strategy,
        symbol="BTCUSDT",
        timeframe="5m",
        live_enabled=False,
        initial_capital=Decimal("1000"),
    )
    db_session.add(bot)
    await db_session.commit()
    return bot


@pytest.mark.asyncio
async def test_stale_candles_block_new_trades(db_session):
    await _bot(db_session, "bot-stale")
    runner = BotRunner(
        bot_id="bot-stale",
        session_factory=async_sessionmaker(db_session.bind, expire_on_commit=False),
        account_id="competition",
        mode="DEMO",
        symbol="BTCUSDT",
        timeframe="5m",
        strategy_name="donchian_breakout",
        risk_config=_risk(),
        adapter=_MockAdapter(last_close_seconds_ago=3600),
    )
    BotRunner.register(runner)
    runner.status = BotStatus.RUNNING
    await runner._load_strategy()
    assert runner.strategy_instance is not None, runner.errors
    await runner._tick()

    orders = (await db_session.execute(select(TradingOrder))).scalars().all()
    assert orders == []
    health = runner.health()
    assert health["candle_fresh"] is False
    assert health["state"] in ("DEGRADED", "STALE")
    events = (await db_session.execute(select(TradingEvent))).scalars().all()
    assert any(e.event_type == "MARKET_DATA_UNAVAILABLE" for e in events)
    BotRunner.unregister("bot-stale")


class _IncompleteBreakoutAdapter:
    """Returns a still-forming final bar that would trigger a breakout."""

    async def get_orderbook(self, symbol: str) -> dict:
        return {
            "status": "ok",
            "lastTradePrice": "100",
            "bids": [["99.95", "1"]],
            "asks": [["100.05", "1"]],
        }

    async def get_ohlcv(self, symbol: str, resolution: str, **kwargs) -> dict:
        now = int(datetime.now(UTC).timestamp())
        # The last bar opens 10s ago and closes in the future; every earlier
        # bar is safely closed.
        times = [now - 10 - (59 - i) * 300 for i in range(60)]
        closes = [100.0] * 59 + [200.0]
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
async def test_unclosed_bar_is_never_evaluated_or_traded(db_session):
    await _bot(db_session, "bot-unclosed")
    runner = BotRunner(
        bot_id="bot-unclosed",
        session_factory=async_sessionmaker(db_session.bind, expire_on_commit=False),
        account_id="competition",
        mode="DEMO",
        symbol="BTCUSDT",
        timeframe="5m",
        strategy_name="donchian_breakout",
        risk_config=_risk(),
        adapter=_IncompleteBreakoutAdapter(),
    )
    BotRunner.register(runner)
    runner.status = BotStatus.RUNNING
    await runner._load_strategy()
    assert runner.strategy_instance is not None, runner.errors
    await runner._tick()

    orders = (await db_session.execute(select(TradingOrder))).scalars().all()
    assert orders == []
    events = (
        await db_session.execute(
            select(TradingEvent).where(TradingEvent.event_type == "STRATEGY_EVALUATION")
        )
    ).scalars().all()
    assert len(events) == 1
    payload = json.loads(events[0].payload)
    assert payload["candle"]["is_closed"] is True
    assert payload["market"]["symbol"] == "BTCUSDT"
    assert payload["market"]["timeframe"] == "5m"
    # The forming 200.0 bar was dropped; the last closed bar closed at 100.0.
    assert Decimal(payload["candle"]["close"]) == Decimal("100")
    BotRunner.unregister("bot-unclosed")


@pytest.mark.asyncio
async def test_runner_sends_no_duplicate_order_for_restored_bar(db_session):
    bot = await _bot(db_session, "bot-restore")
    adapter = _MockAdapter()
    last_bar_open = datetime.fromtimestamp(int(datetime.now(UTC).timestamp()), tz=UTC)
    bot.strategy_state = json.dumps({"last_evaluated_bar": last_bar_open.isoformat(), "acted_bars": []})
    db_session.add(
        TradingPosition(
            id="pos-open",
            bot_id=bot.id,
            account_id=bot.account_id,
            mode=BotMode.DEMO,
            symbol="BTCUSDT",
            side=OrderSide.BUY,
            quantity=Decimal("0.5"),
            avg_entry_price=Decimal("90"),
            realized_pnl=ZERO,
            unrealized_pnl=ZERO,
            entry_fee=Decimal("0.05"),
            exit_fee=ZERO,
            opened_at=datetime.now(UTC) - timedelta(hours=2),
        )
    )
    db_session.add(
        TradingPosition(
            id="pos-closed",
            bot_id=bot.id,
            account_id=bot.account_id,
            mode=BotMode.DEMO,
            symbol="BTCUSDT",
            side=OrderSide.BUY,
            quantity=ZERO,
            avg_entry_price=Decimal("80"),
            realized_pnl=Decimal("1.5"),
            unrealized_pnl=ZERO,
            entry_fee=Decimal("0.04"),
            exit_fee=Decimal("0.05"),
            gross_pnl=Decimal("2.0"),
            net_pnl=Decimal("1.91"),
            exit_price=Decimal("84"),
            exit_reason="take_profit",
            opened_at=datetime.now(UTC) - timedelta(days=1),
            closed_at=datetime.now(UTC) - timedelta(hours=12),
        )
    )
    await db_session.commit()

    runner = BotRunner(
        bot_id="bot-restore",
        session_factory=async_sessionmaker(db_session.bind, expire_on_commit=False),
        account_id="competition",
        mode="DEMO",
        symbol="BTCUSDT",
        timeframe="5m",
        strategy_name="donchian_breakout",
        risk_config=_risk(),
        adapter=adapter,
    )
    BotRunner.register(runner)
    await runner._hydrate_from_db()
    await runner._load_strategy()
    runner.portfolio.register("bot-restore", "competition", "DEMO", Decimal("500"), initial_capital=Decimal("1000"))
    await runner._restore_accounting()

    assert runner._has_position
    assert runner.position.quantity == Decimal("0.5")
    assert runner._realized_total == Decimal("1.91")
    assert runner.portfolio.get("bot-restore").allocated_capital == Decimal("45")
    assert runner.portfolio.get("bot-restore").equity == Decimal("1001.91")

    await runner._tick()
    # The current bar was already evaluated before the restart: no new entry
    # and no duplicate evaluation event. A bracket exit for the restored
    # in-profit position is legitimate, but it must not re-enter.
    orders = (await db_session.execute(select(TradingOrder))).scalars().all()
    assert [o for o in orders if o.side == OrderSide.BUY] == []
    events = (await db_session.execute(select(TradingEvent))).scalars().all()
    assert not any(e.event_type == "STRATEGY_EVALUATION" for e in events)
    # The take-profit close is booked once and increases realized P&L net of fees.
    assert runner.position is None
    assert runner.portfolio.get("bot-restore").realized_pnl > Decimal("1.91")
    BotRunner.unregister("bot-restore")


@pytest.mark.asyncio
async def test_only_one_active_instance_per_configuration(db_session):
    await _bot(db_session, "bot-one")
    await _bot(db_session, "bot-two")
    factory = async_sessionmaker(db_session.bind, expire_on_commit=False)
    base = dict(
        session_factory=factory,
        account_id="competition",
        mode="DEMO",
        symbol="BTCUSDT",
        timeframe="5m",
        strategy_name="donchian_breakout",
        risk_config=_risk(),
        adapter=_MockAdapter(),
    )
    first = BotRunner(bot_id="bot-one", **base)
    second = BotRunner(bot_id="bot-two", **base)
    BotRunner.register(first)
    BotRunner.register(second)
    await first.start()
    try:
        with pytest.raises(RuntimeError):
            await second.start()
    finally:
        await first.stop()
        BotRunner.unregister("bot-one")
        BotRunner.unregister("bot-two")


@pytest.mark.asyncio
async def test_temporary_data_outage_halts_then_recovers(db_session):
    await _bot(db_session, "bot-outage")
    runner = BotRunner(
        bot_id="bot-outage",
        session_factory=async_sessionmaker(db_session.bind, expire_on_commit=False),
        account_id="competition",
        mode="DEMO",
        symbol="BTCUSDT",
        timeframe="5m",
        strategy_name="donchian_breakout",
        risk_config=_risk(),
        adapter=_MockAdapter(break_after=0),
    )
    BotRunner.register(runner)
    await runner._load_strategy()
    for _ in range(3):
        await runner._tick()
    assert runner.risk.state.trading_halted
    assert "repeated market data" in (runner.risk.state.halt_reason or "")

    runner.adapter = _MockAdapter()
    for _ in range(3):
        await runner._tick()
    assert not runner.risk.state.trading_halted
    events = (await db_session.execute(select(TradingEvent))).scalars().all()
    assert any(e.event_type == "BOT_HALTED" for e in events)
    assert any(e.event_type == "BOT_RESUMED" for e in events)
    BotRunner.unregister("bot-outage")


# ----------------------------------------------------------- intelligence


@pytest.mark.asyncio
async def test_intelligence_is_persisted_deduped_and_hydrated(db_session):
    now = datetime.now(UTC)
    result = IntelligenceResult(
        agent_id="news_agent",
        agent_version="1.0.0",
        asset="BTC",
        market="crypto",
        observed_at=now,
        published_at=now - timedelta(minutes=5),
        source="test-feed",
        source_url="https://example.com/btc",
        findings={"title": "ETF approval"},
        sentiment="bullish",
        confidence=0.7,
        relevance_horizon="short",
        evidence=["ETF approval"],
        uncertainty="heuristic",
        data_freshness="live",
    )
    bus = IntelligenceBus()
    assert await record_observation(db_session, result, bus=bus) is True
    assert await record_observation(db_session, result, bus=bus) is False
    await db_session.commit()
    events = (await db_session.execute(select(TradingEvent))).scalars().all()
    assert len(events) == 2
    payload = json.loads(events[0].payload)
    assert payload["source_url"] == "https://example.com/btc"
    assert payload["published_at"] is not None
    assert payload["observed_at"] is not None

    loaded = await load_recent_observations(db_session, asset="BTC")
    assert len(loaded) >= 1
    fresh_bus = IntelligenceBus()
    accepted = fresh_bus.hydrate(loaded)
    assert accepted == 1
    assert fresh_bus.latest("BTC")[0].fingerprint() == result.fingerprint()


# --------------------------------------------------------------- benchmark


def test_buy_and_hold_benchmark_includes_fees_and_places_no_orders():
    start = datetime(2026, 12, 1, tzinfo=UTC)
    bars = [
        BenchmarkBar(start, Decimal("100"), Decimal("101"), Decimal("99"), Decimal("100")),
        BenchmarkBar(start + timedelta(hours=1), Decimal("100"), Decimal("111"), Decimal("99"), Decimal("110")),
    ]
    result = buy_and_hold(bars, capital=Decimal("1000"), fee_rate=Decimal("0.001"))
    assert result["available"] is True
    assert result["orders_placed"] == 0
    assert Decimal(result["net_pnl"]) > 0
    assert Decimal(result["net_pnl"]) < Decimal(result["gross_pnl"])
    assert Decimal(result["final_equity"]) < Decimal("1100")
    assert Decimal(result["fees"]) > 0


def test_strategy_discovery_still_works():
    report = discover_strategies()
    assert not report.errors


@pytest.mark.asyncio
async def test_jsonl_export_keeps_base_asset_intelligence(db_session, monkeypatch):
    from app.api.routes import trading as trading_routes

    db_session.add_all(
        [
            TradingEvent(
                id="evt-export-trade",
                timestamp=datetime.now(UTC),
                event_type="STRATEGY_EVALUATION",
                market="BTCUSDT",
                payload=json.dumps({"decision": {"kind": "hold"}}),
            ),
            TradingEvent(
                id="evt-export-news",
                timestamp=datetime.now(UTC),
                event_type="NEWS_OBSERVATION",
                market="BTC",
                payload=json.dumps({"source_url": "https://example.test/a"}),
            ),
        ]
    )
    await db_session.commit()
    monkeypatch.setattr(
        trading_routes,
        "SessionFactory",
        async_sessionmaker(db_session.bind, expire_on_commit=False),
    )

    response = await trading_routes.export_events(symbol="BTCUSDT")
    body = "".join([chunk async for chunk in response.body_iterator])
    rows = [json.loads(line) for line in body.splitlines()]
    assert {row["market"] for row in rows} == {"BTC", "BTCUSDT"}
    assert any(row["event_type"] == "NEWS_OBSERVATION" for row in rows)


@pytest.mark.asyncio
async def test_shutdown_keeps_bot_resumable(db_session):
    await _bot(db_session, "bot-shutdown")
    runner = BotRunner(
        bot_id="bot-shutdown",
        session_factory=async_sessionmaker(db_session.bind, expire_on_commit=False),
        account_id="competition",
        mode="DEMO",
        symbol="BTCUSDT",
        timeframe="1h",
        strategy_name="donchian_breakout",
        risk_config=_risk(),
    )
    BotRunner.register(runner)
    runner.status = BotStatus.RUNNING

    await stop_all_runners()

    bot = await db_session.get(TradingBotInstance, "bot-shutdown")
    await db_session.refresh(bot)
    # A graceful process shutdown must not look like an operator stop; startup
    # recovery resumes RUNNING or STOPPING bots.
    assert bot.status == BotStatus.STOPPING


@pytest.mark.asyncio
async def test_multi_fill_close_keeps_whole_trade_pnl(db_session):
    ex = DemoExecutor(
        db_session,
        config=ExecutionSimConfig(
            taker_fee_rate=Decimal("0.001"),
            slippage_bps=Decimal("0"),
            spread_bps=Decimal("0"),
        ),
    )
    await ex.submit_market_order(
        account_id="acc2",
        bot_id=None,
        symbol="BTCUSDT",
        side=OrderSide.BUY,
        quantity=Decimal("0.2"),
        market_price=Decimal("100"),
        client_order_id="mb",
    )
    await db_session.commit()
    for cid in ("ms1", "ms2"):
        await ex.submit_market_order(
            account_id="acc2",
            bot_id=None,
            symbol="BTCUSDT",
            side=OrderSide.SELL,
            quantity=Decimal("0.1"),
            market_price=Decimal("110"),
            client_order_id=cid,
        )
        await db_session.commit()
    pos = (
        await db_session.execute(
            select(TradingPosition).where(TradingPosition.account_id == "acc2")
        )
    ).scalar_one()
    assert pos.closed_at is not None
    assert pos.gross_pnl == Decimal("2.0")
    assert pos.net_pnl == pos.realized_pnl
    assert pos.net_pnl < pos.gross_pnl
    assert pos.entry_fee > ZERO
    assert pos.exit_fee > ZERO


@pytest.mark.asyncio
async def test_realized_total_accumulates_across_trades(db_session):
    await _bot(db_session, "bot-pnl")
    runner = BotRunner(
        bot_id="bot-pnl",
        session_factory=async_sessionmaker(db_session.bind, expire_on_commit=False),
        account_id="competition",
        mode="DEMO",
        symbol="BTCUSDT",
        timeframe="1h",
        strategy_name="donchian_breakout",
        risk_config=_risk(),
    )
    BotRunner.register(runner)
    await runner._restore_accounting()

    for idx, net in enumerate((Decimal("5"), Decimal("2")), start=1):
        pos = TradingPosition(
            id=f"pos-{idx}",
            bot_id="bot-pnl",
            account_id="competition",
            mode=BotMode.DEMO,
            symbol="BTCUSDT",
            side=OrderSide.BUY,
            quantity=ZERO,
            avg_entry_price=Decimal("100"),
            realized_pnl=net,
            unrealized_pnl=ZERO,
            entry_fee=Decimal("0.1"),
            exit_fee=Decimal("0.1"),
            gross_pnl=net + Decimal("0.2"),
            net_pnl=net,
            exit_price=Decimal("101"),
            exit_reason="strategy_exit",
            opened_at=datetime.now(UTC) - timedelta(hours=1),
            closed_at=datetime.now(UTC),
        )
        db_session.add(pos)
        await db_session.commit()
        await runner._record_close(
            SimpleNamespace(id=f"order-{idx}"),
            SimpleNamespace(fee=Decimal("0.1"), average_price=Decimal("101")),
            "corr",
            position_id=pos.id,
        )

    assert runner._realized_total == Decimal("7")
    BotRunner.unregister("bot-pnl")


def test_orderbook_exchange_timestamp_is_utc():
    book = OrderBook.from_nobitex(
        {
            "status": "ok",
            "lastUpdate": 1700000000000,
            "lastTradePrice": "100",
            "bids": [["99", "1"]],
            "asks": [["101", "1"]],
        }
    )
    assert book is not None
    assert book.updated_at is not None
    assert book.updated_at.tzinfo is not None
    assert book.updated_at == datetime.fromtimestamp(1700000000, tz=UTC)


@pytest.mark.asyncio
async def test_halted_bot_still_runs_protective_stop(db_session):
    bot = await _bot(db_session, "bot-halt")
    db_session.add(
        TradingPosition(
            id="pos-halt",
            bot_id=bot.id,
            account_id=bot.account_id,
            mode=BotMode.DEMO,
            symbol="BTCUSDT",
            side=OrderSide.BUY,
            quantity=Decimal("1"),
            avg_entry_price=Decimal("100"),
            realized_pnl=ZERO,
            unrealized_pnl=ZERO,
            entry_fee=Decimal("0.25"),
            exit_fee=ZERO,
            stop_price=Decimal("95"),
            target_price=Decimal("110"),
            opened_at=datetime.now(UTC) - timedelta(hours=1),
        )
    )
    await db_session.commit()

    runner = BotRunner(
        bot_id="bot-halt",
        session_factory=async_sessionmaker(db_session.bind, expire_on_commit=False),
        account_id="competition",
        mode="DEMO",
        symbol="BTCUSDT",
        timeframe="1h",
        strategy_name="donchian_breakout",
        risk_config=_risk(),
    )
    BotRunner.register(runner)
    await runner._restore_accounting()
    runner.last_price = Decimal("90")
    runner.risk.halt("drawdown")

    await runner._check_bracket_exits(_book(), Decimal("90"), "corr-halt")

    row = await db_session.get(TradingPosition, "pos-halt")
    await db_session.refresh(row)
    assert row.closed_at is not None
    assert row.exit_reason == "stop_loss"
    BotRunner.unregister("bot-halt")


@pytest.mark.asyncio
async def test_halt_blocks_resting_entry_fills_but_not_expiry(db_session):
    ex = DemoExecutor(db_session)
    result = await ex.submit_limit_order(
        account_id="acc",
        bot_id=None,
        symbol="BTCUSDT",
        side=OrderSide.BUY,
        quantity=Decimal("0.1"),
        limit_price=Decimal("100"),
        reference_price=Decimal("101"),
        client_order_id="halt-entry",
        orderbook=_book(bid="99", ask="101"),
    )
    await db_session.commit()

    blocked = await ex.process_open_orders(
        bot_id=None,
        orderbook=_book(bid="99", ask="99.5"),
        block_entries=True,
    )
    await db_session.commit()
    assert blocked == []
    assert result.order.status == OrderStatus.SUBMITTED

    result.order.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    await db_session.commit()
    expired = await ex.process_open_orders(
        bot_id=None,
        orderbook=_book(bid="99", ask="99.5"),
        block_entries=True,
    )
    await db_session.commit()
    assert expired[0].order.status == OrderStatus.EXPIRED
