#!/usr/bin/env python
"""Deterministic Stage 3AG pipeline probe against the real DEMO database.

This is a verification tool, not a trading strategy. It drives the real
``BotRunner`` tick path (strategy → risk → ``ExecutionService`` →
``DemoExecutor`` → Postgres) with a scripted order book and closed candles so
that a BUY and a strategy-driven SELL are guaranteed to be exercised once.

Usage (host, with the verification Postgres on 15432):

    DATABASE_URL=postgresql+asyncpg://btcbot:btcbot@localhost:15432/btcbot \
      .venv/bin/python scripts/stage3ag_pipeline_probe.py

It never enables LIVE trading and does not touch the research candles.
"""

from __future__ import annotations

import asyncio
import os
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.models.trading import (
    BotMode,
    BotStatus,
    TradingBotInstance,
    TradingEvent,
    TradingFill,
    TradingOrder,
    TradingPosition,
)
from app.services.trading.bot_runner import BotRunner
from app.services.trading.risk import RiskConfig

BOT_ID = "verify_pipeline_3ag"
ACCOUNT = "verification"
TIMEFRAME_SECONDS = 300
BAR_COUNT = 60
FLAT = 100.0


def _book(last: float) -> dict:
    return {
        "status": "ok",
        "lastTradePrice": str(last),
        "bids": [[str(last - 0.1), "10"]],
        "asks": [[str(last + 0.1), "10"]],
    }


def _bars(now: datetime, *, seconds_ago: int, last_close: float) -> dict:
    end = now - timedelta(seconds=seconds_ago)
    times = [
        int((end - timedelta(seconds=(BAR_COUNT - 1 - i) * TIMEFRAME_SECONDS)).timestamp())
        for i in range(BAR_COUNT)
    ]
    closes = [FLAT] * (BAR_COUNT - 1) + [last_close]
    opens = [FLAT] * (BAR_COUNT - 1) + [last_close]
    return {
        "s": "ok",
        "t": times,
        "o": opens,
        "h": [FLAT + 0.1] * (BAR_COUNT - 1) + [max(last_close, FLAT) + 0.1],
        "l": [FLAT - 0.1] * (BAR_COUNT - 1) + [min(last_close, FLAT) - 0.1],
        "c": closes,
        "v": [1.0] * BAR_COUNT,
    }


class _ScriptedAdapter:
    def __init__(self, phases: list[tuple[float, dict]]) -> None:
        self._phases = phases
        self._index = -1

    async def get_orderbook(self, symbol: str) -> dict:
        self._index += 1
        return _book(self._phases[self._index][0])

    async def get_ohlcv(self, symbol: str, resolution: str, **kwargs) -> dict:
        return self._phases[self._index][1]


def _risk() -> RiskConfig:
    return RiskConfig(
        risk_per_trade=Decimal("0.02"),
        max_quote_per_trade=Decimal("100"),
        max_position_size=Decimal("1000"),
        max_capital_allocation=Decimal("500"),
        max_simultaneous_positions=1,
        min_time_between_orders_seconds=0,
        max_order_frequency_per_hour=100,
        min_order_size=Decimal("1"),
        stale_data_seconds=120,
    )


async def _ensure_bot(factory) -> None:
    async with factory() as session:
        bot = await session.get(TradingBotInstance, BOT_ID)
        if bot is None:
            session.add(
                TradingBotInstance(
                    id=BOT_ID,
                    account_id=ACCOUNT,
                    mode=BotMode.DEMO,
                    status=BotStatus.STOPPED,
                    strategy_name="donchian_breakout",
                    symbol="BTCUSDT",
                    timeframe="5m",
                    live_enabled=False,
                    initial_capital=Decimal("1000"),
                )
            )
            await session.commit()


async def main() -> int:
    url = os.environ.get(
        "DATABASE_URL", "postgresql+asyncpg://btcbot:btcbot@localhost:15432/btcbot"
    )
    engine = create_async_engine(url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    await _ensure_bot(factory)

    now = datetime.now(UTC)
    adapter = _ScriptedAdapter(
        [
            (140.0, _bars(now, seconds_ago=600, last_close=140.0)),  # breakout -> BUY
            (50.0, _bars(now, seconds_ago=300, last_close=50.0)),  # breakdown -> SELL
        ]
    )
    runner = BotRunner(
        bot_id=BOT_ID,
        session_factory=factory,
        account_id=ACCOUNT,
        mode="DEMO",
        symbol="BTCUSDT",
        timeframe="5m",
        strategy_name="donchian_breakout",
        risk_config=_risk(),
        adapter=adapter,
    )
    BotRunner.register(runner)
    runner.status = BotStatus.RUNNING
    await runner._restore_accounting()
    await runner._load_strategy()
    if runner.strategy_instance is None:
        print("strategy failed to load:", runner.errors)
        return 1

    await runner._tick()  # BUY
    await runner._tick()  # strategy SELL

    async with factory() as session:
        orders = (
            (
                await session.execute(
                    select(TradingOrder)
                    .where(TradingOrder.bot_id == BOT_ID)
                    .order_by(TradingOrder.created_at)
                )
            )
            .scalars()
            .all()
        )
        print(f"\n{BOT_ID}: {len(orders)} orders")
        for order in orders:
            print(
                f"  {order.side.value:<4} {order.order_type.value:<6} "
                f"qty={order.quantity} filled={order.filled_quantity} "
                f"status={order.status.value}"
            )

        fills = (
            (
                await session.execute(
                    select(TradingFill)
                    .join(TradingOrder, TradingOrder.id == TradingFill.order_id)
                    .where(TradingOrder.bot_id == BOT_ID)
                    .order_by(TradingFill.created_at)
                )
            )
            .scalars()
            .all()
        )
        print(f"  fills={len(fills)} simulated={all(f.is_simulated for f in fills)}")

        position = (
            (await session.execute(select(TradingPosition).where(TradingPosition.bot_id == BOT_ID)))
            .scalars()
            .first()
        )
        if position is not None:
            print(
                f"  position closed={position.closed_at is not None} "
                f"exit_reason={position.exit_reason} net_pnl={position.net_pnl}"
            )

        outcomes = (
            (
                await session.execute(
                    select(TradingEvent)
                    .where(
                        TradingEvent.bot_id == BOT_ID,
                        TradingEvent.event_type == "SIGNAL_OUTCOME",
                    )
                    .order_by(TradingEvent.timestamp)
                )
            )
            .scalars()
            .all()
        )
        print(f"  SIGNAL_OUTCOME events={len(outcomes)}")
        for event in outcomes:
            print(f"    {event.payload}")

    await engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
