"""Deterministic decision → execution pipeline evidence for Stage 3AG.

These tests do not mock the trading engine: they drive the real ``BotRunner``
tick path (strategy → risk → ``ExecutionService`` → ``DemoExecutor`` → DB) with
a scripted market adapter, and assert that a BUY and a SELL both reach the
persistent DEMO book. They also pin the structured pipeline diagnostics that
explain *why* an evaluation did or did not trade.
"""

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
    OrderStatus,
    TradingBotInstance,
    TradingEvent,
    TradingFill,
    TradingOrder,
    TradingPosition,
)
from app.services.trading.bot_runner import BotRunner
from app.services.trading.risk import RiskConfig

ZERO = Decimal("0")
TIMEFRAME_SECONDS = 300
BAR_COUNT = 60
FLAT = 100.0


def _risk(**overrides) -> RiskConfig:
    values = dict(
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
    values.update(overrides)
    return RiskConfig(**values)


def _book(last: float) -> dict:
    return {
        "status": "ok",
        "lastTradePrice": str(last),
        "bids": [[str(last - 0.1), "10"]],
        "asks": [[str(last + 0.1), "10"]],
    }


def _ohlcv(now: datetime, *, last_open_seconds_ago: int, last_close: float) -> dict:
    """Return ``BAR_COUNT`` closed 5m bars ending at a chosen open time.

    The final bar's window (the prior 20 bars) is flat at ``FLAT`` so the
    strategy sees an unambiguous breakout/breakdown at ``last_close``.
    """
    end = now - timedelta(seconds=last_open_seconds_ago)
    times = [
        int((end - timedelta(seconds=(BAR_COUNT - 1 - i) * TIMEFRAME_SECONDS)).timestamp())
        for i in range(BAR_COUNT)
    ]
    closes = [FLAT] * (BAR_COUNT - 1) + [last_close]
    opens = [FLAT] * (BAR_COUNT - 1) + [last_close]
    highs = [FLAT + 0.1] * (BAR_COUNT - 1) + [max(last_close, FLAT) + 0.1]
    lows = [FLAT - 0.1] * (BAR_COUNT - 1) + [min(last_close, FLAT) - 0.1]
    return {
        "s": "ok",
        "t": times,
        "o": opens,
        "h": highs,
        "l": lows,
        "c": closes,
        "v": [1.0] * BAR_COUNT,
    }


class _ScriptedAdapter:
    """Serve one market snapshot per tick from a fixed phase list."""

    def __init__(self, phases: list[tuple[float, dict]]) -> None:
        self._phases = phases
        self._index = -1

    async def get_orderbook(self, symbol: str) -> dict:
        self._index += 1
        price, _ = self._phases[self._index]
        return _book(price)

    async def get_ohlcv(self, symbol: str, resolution: str, **kwargs) -> dict:
        _, candles = self._phases[self._index]
        return candles


def _breakout_then_breakdown(now: datetime) -> _ScriptedAdapter:
    return _ScriptedAdapter(
        [
            (140.0, _ohlcv(now, last_open_seconds_ago=600, last_close=140.0)),
            (50.0, _ohlcv(now, last_open_seconds_ago=300, last_close=50.0)),
        ]
    )


async def _bot(
    db_session, bot_id: str, *, strategy: str = "donchian_breakout"
) -> TradingBotInstance:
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


def _runner(db_session, bot_id: str, adapter, *, risk: RiskConfig | None = None) -> BotRunner:
    runner = BotRunner(
        bot_id=bot_id,
        session_factory=async_sessionmaker(db_session.bind, expire_on_commit=False),
        account_id="competition",
        mode="DEMO",
        symbol="BTCUSDT",
        timeframe="5m",
        strategy_name="donchian_breakout",
        risk_config=risk or _risk(),
        adapter=adapter,
    )
    BotRunner.register(runner)
    runner.status = BotStatus.RUNNING
    return runner


async def _events(db_session, event_type: str) -> list[TradingEvent]:
    return list(
        (
            await db_session.execute(
                select(TradingEvent).where(TradingEvent.event_type == event_type)
            )
        )
        .scalars()
        .all()
    )


@pytest.mark.asyncio
async def test_donchian_buy_and_strategy_sell_round_trip_through_real_engine(db_session):
    """A breakout enters, a breakdown exits, both via DemoExecutor + DB."""
    now = datetime.now(UTC)
    bot = await _bot(db_session, "bot-3ag-roundtrip")
    runner = _runner(db_session, bot.id, _breakout_then_breakdown(now))
    await runner._restore_accounting()
    await runner._load_strategy()
    assert runner.strategy_instance is not None, runner.errors

    # ---- tick 1: breakout bar -> BUY ------------------------------------
    await runner._tick()

    orders = list((await db_session.execute(select(TradingOrder))).scalars().all())
    assert len(orders) == 1
    buy = orders[0]
    assert buy.side is OrderSide.BUY
    assert buy.order_type.value == "MARKET"
    assert buy.status is OrderStatus.FILLED
    assert buy.filled_quantity > ZERO

    open_positions = [
        p
        for p in (await db_session.execute(select(TradingPosition))).scalars().all()
        if p.closed_at is None
    ]
    assert len(open_positions) == 1
    assert runner.position is not None
    assert runner.last_pipeline_outcome is not None
    assert runner.last_pipeline_outcome["side"] == "BUY"
    assert runner.last_pipeline_outcome["outcome"] == "acted"
    assert runner.last_pipeline_outcome["stage"] == "execution"

    # The trade is attributed to the bot's own virtual portfolio.
    assert runner.portfolio.get(bot.id).allocated_capital > ZERO

    # ---- tick 2: breakdown bar -> strategy SELL -------------------------
    await runner._tick()
    db_session.expunge_all()

    orders = list(
        (await db_session.execute(select(TradingOrder).order_by(TradingOrder.created_at)))
        .scalars()
        .all()
    )
    assert [o.side for o in orders] == [OrderSide.BUY, OrderSide.SELL]
    sell = orders[1]
    assert sell.status is OrderStatus.FILLED
    assert sell.filled_quantity > ZERO

    closed = (
        await db_session.execute(select(TradingPosition).where(TradingPosition.bot_id == bot.id))
    ).scalar_one()
    assert closed.closed_at is not None
    assert closed.exit_reason == "strategy_exit"
    assert closed.net_pnl is not None
    assert runner.position is None
    assert runner.last_pipeline_outcome is not None
    assert runner.last_pipeline_outcome["side"] == "SELL"
    assert runner.last_pipeline_outcome["outcome"] == "acted"

    # Both sides produced persisted simulated fills.
    fills = list((await db_session.execute(select(TradingFill))).scalars().all())
    assert len(fills) == 2
    assert all(f.is_simulated for f in fills)

    # Exactly one SIGNAL_OUTCOME per actionable decision, none for HOLDs.
    outcomes = await _events(db_session, "SIGNAL_OUTCOME")
    assert len(outcomes) == 2
    assert [json.loads(e.payload)["side"] for e in outcomes] == ["BUY", "SELL"]
    assert all(json.loads(e.payload)["outcome"] == "acted" for e in outcomes)

    BotRunner.unregister(bot.id)


@pytest.mark.asyncio
async def test_hold_bar_emits_no_signal_outcome(db_session):
    """Non-actionable bars stay quiet: one evaluation, zero outcome events."""
    now = datetime.now(UTC)
    bot = await _bot(db_session, "bot-3ag-hold")
    adapter = _ScriptedAdapter([(FLAT, _ohlcv(now, last_open_seconds_ago=300, last_close=FLAT))])
    runner = _runner(db_session, bot.id, adapter)
    await runner._restore_accounting()
    await runner._load_strategy()

    await runner._tick()

    evaluations = await _events(db_session, "STRATEGY_EVALUATION")
    assert len(evaluations) == 1
    assert json.loads(evaluations[0].payload)["decision"]["kind"] == "hold"
    assert await _events(db_session, "SIGNAL_OUTCOME") == []
    assert runner.last_pipeline_outcome is not None
    assert runner.last_pipeline_outcome["outcome"] == "hold"
    assert runner.last_pipeline_outcome["actionable"] is False
    assert (await db_session.execute(select(TradingOrder))).scalars().all() == []

    BotRunner.unregister(bot.id)


@pytest.mark.asyncio
async def test_sizing_gate_is_recorded_when_order_would_be_too_small(db_session):
    """A blocked entry records its exact gate instead of failing silently."""
    now = datetime.now(UTC)
    bot = await _bot(db_session, "bot-3ag-sizing")
    adapter = _ScriptedAdapter([(140.0, _ohlcv(now, last_open_seconds_ago=300, last_close=140.0))])
    runner = _runner(
        db_session,
        bot.id,
        adapter,
        risk=_risk(max_quote_per_trade=Decimal("0.001")),
    )
    await runner._restore_accounting()
    await runner._load_strategy()

    await runner._tick()

    assert (await db_session.execute(select(TradingOrder))).scalars().all() == []
    outcome = runner.last_pipeline_outcome
    assert outcome is not None
    assert outcome["side"] == "BUY"
    assert outcome["actionable"] is True
    assert outcome["stage"] == "sizing"
    assert outcome["outcome"] == "skipped"
    assert "below minimum" in outcome["reason"]

    outcomes = await _events(db_session, "SIGNAL_OUTCOME")
    assert len(outcomes) == 1
    payload = json.loads(outcomes[0].payload)
    assert payload["stage"] == "sizing"
    assert payload["outcome"] == "skipped"

    BotRunner.unregister(bot.id)


@pytest.mark.asyncio
async def test_two_demo_bots_keep_independent_portfolios(db_session):
    """Entering/closing one bot never moves another bot's virtual portfolio."""
    now = datetime.now(UTC)
    await _bot(db_session, "bot-3ag-alpha")
    await _bot(db_session, "bot-3ag-beta")

    alpha = _runner(db_session, "bot-3ag-alpha", _breakout_then_breakdown(now))
    beta = _runner(
        db_session,
        "bot-3ag-beta",
        _ScriptedAdapter([(FLAT, _ohlcv(now, last_open_seconds_ago=300, last_close=FLAT))]),
    )
    await alpha._restore_accounting()
    await beta._restore_accounting()
    await alpha._load_strategy()
    await beta._load_strategy()

    alpha_snapshot_before = alpha.portfolio.snapshot("bot-3ag-alpha")
    beta_snapshot_before = beta.portfolio.snapshot("bot-3ag-beta")
    assert alpha_snapshot_before["allocated_capital"] == "0"
    assert beta_snapshot_before["allocated_capital"] == "0"

    await alpha._tick()  # enters
    await beta._tick()  # holds

    alpha_open = alpha.portfolio.snapshot("bot-3ag-alpha")
    beta_open = beta.portfolio.snapshot("bot-3ag-beta")
    assert Decimal(alpha_open["allocated_capital"]) > ZERO
    assert Decimal(beta_open["allocated_capital"]) == ZERO
    assert Decimal(beta_open["realized_pnl"]) == ZERO

    beta_orders = (
        (
            await db_session.execute(
                select(TradingOrder).where(TradingOrder.bot_id == "bot-3ag-beta")
            )
        )
        .scalars()
        .all()
    )
    assert beta_orders == []
    beta_positions = (
        (
            await db_session.execute(
                select(TradingPosition).where(TradingPosition.bot_id == "bot-3ag-beta")
            )
        )
        .scalars()
        .all()
    )
    assert beta_positions == []

    await alpha._tick()  # exits

    alpha_closed = alpha.portfolio.snapshot("bot-3ag-alpha")
    beta_closed = beta.portfolio.snapshot("bot-3ag-beta")
    assert Decimal(alpha_closed["allocated_capital"]) == ZERO
    assert Decimal(beta_closed["allocated_capital"]) == ZERO
    assert beta_closed["realized_pnl"] == beta_open["realized_pnl"] == "0"
    assert Decimal(alpha_closed["realized_pnl"]) != ZERO

    BotRunner.unregister("bot-3ag-alpha")
    BotRunner.unregister("bot-3ag-beta")
