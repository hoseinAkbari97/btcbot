from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, UTC, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.trading import BotStatus, TradingBotInstance, TradingSignal
from app.services.trading.demo_executor import DemoExecutor
from app.services.trading.risk import RiskManager, RiskConfig


def _uid(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


class BotRunner:
    """In-process persistent bot instance. One per bot_id."""

    _instances: dict[str, "BotRunner"] = {}

    def __init__(
        self,
        bot_id: str,
        session_factory: async_sessionmaker,
        *,
        account_id: str,
        mode: str,
        symbol: str,
        timeframe: str,
        strategy_name: str = "donchian",
        adapter: Any = None,
        risk_config: RiskConfig | None = None,
    ) -> None:
        self.bot_id = bot_id
        self.session_factory = session_factory
        self.account_id = account_id
        self.mode = mode
        self.symbol = symbol
        self.timeframe = timeframe
        self.strategy_name = strategy_name
        self.adapter = adapter
        self.risk = RiskManager(risk_config)
        self.status = BotStatus.STOPPED
        self._task: asyncio.Task | None = None
        self._stop_event = asyncio.Event()
        self.last_price: Decimal | None = None
        self.last_market_ts: datetime | None = None
        self.recent_signals: list[dict[str, Any]] = []
        self.errors: list[str] = []
        self._tick_count: int = 0
        self._has_position: bool = False

    @classmethod
    def get(cls, bot_id: str) -> "BotRunner | None":
        return cls._instances.get(bot_id)

    @classmethod
    def register(cls, runner: "BotRunner") -> None:
        cls._instances[runner.bot_id] = runner

    async def start(self) -> None:
        if self._task is not None and not self._task.done():
            return
        self.status = BotStatus.STARTING
        self._stop_event.clear()
        await self._set_status(BotStatus.RUNNING)
        self._task = asyncio.create_task(self._loop())

    async def stop(self, graceful: bool = True) -> None:
        self.status = BotStatus.STOPPING
        self._stop_event.set()
        if self._task is not None:
            try:
                await asyncio.wait_for(self._task, timeout=10)
            except asyncio.TimeoutError:
                self._task.cancel()
        await self._set_status(BotStatus.STOPPED)

    async def emergency_stop(self) -> None:
        self.risk.halt("emergency stop")
        await self.stop()

    async def _set_status(self, status: BotStatus) -> None:
        self.status = status
        async with self.session_factory() as session:
            bot = await session.get(TradingBotInstance, self.bot_id)
            if bot is not None:
                bot.status = status
                bot.last_heartbeat = datetime.now(UTC)
                if status == BotStatus.RUNNING and bot.started_at is None:
                    bot.started_at = datetime.now(UTC)
                if status == BotStatus.STOPPED:
                    bot.stopped_at = datetime.now(UTC)
                await session.commit()

    async def _loop(self) -> None:
        try:
            while not self._stop_event.is_set():
                await self._tick()
                try:
                    await asyncio.wait_for(self._stop_event.wait(), timeout=5)
                except asyncio.TimeoutError:
                    pass
        except Exception as exc:
            self.status = BotStatus.ERROR
            self.errors.append(str(exc))
            await self._set_status(BotStatus.ERROR)

    async def _tick(self) -> None:
        now = datetime.now(UTC)
        # fetch price
        price = await self._fetch_price()
        if price is None:
            self.risk.record_error()
            return
        self.last_price = price
        self.last_market_ts = now
        self.risk.reset_errors()
        self.risk.update_equity(price)  # placeholder equity

        # decision
        side = self._decide(price)
        signal_str = side or "HOLD"
        async with self.session_factory() as session:
            sig = TradingSignal(
                id=_uid("sig"),
                bot_id=self.bot_id,
                symbol=self.symbol,
                signal=signal_str,
                price=price,
                reason=f"{self.strategy_name} decision",
                acted=False,
            )
            session.add(sig)
            await session.commit()

        self.recent_signals.append({"time": now.isoformat(), "signal": signal_str, "price": str(price)})
        self.recent_signals = self.recent_signals[-50:]

        if side in ("BUY", "SELL") and self.mode == "DEMO":
            ok, reason = self.risk.check_new_order(quote_amount=Decimal("10"), now=now)
            if not ok:
                await self._record_risk_event(reason)
                return
            # check market data fresh
            fresh, freason = self.risk.check_market_data_fresh(self.last_market_ts, now)
            if not fresh:
                await self._record_risk_event(freason)
                return
            executor = DemoExecutor(session_factory=self.session_factory and None or None) if False else None
            # use session
            async with self.session_factory() as session:
                ex = DemoExecutor(session)
                order = await ex.execute_market_order(
                    account_id=self.account_id,
                    bot_id=self.bot_id,
                    symbol=self.symbol,
                    side=__import__("app.models.trading", fromlist=["OrderSide"]).OrderSide.BUY if side == "BUY" else __import__("app.models.trading", fromlist=["OrderSide"]).OrderSide.SELL,
                    quantity=Decimal("0.001"),
                    market_price=price,
                    client_order_id=f"{self.bot_id}_{uuid.uuid4().hex[:8]}",
                )
                self.risk.record_order(now, Decimal("10"))
                if side == "BUY":
                    self._has_position = True
                else:
                    self._has_position = False
                    self._tick_count = 0
                # mark last signal acted
                await session.commit()

        await self._heartbeat()

    async def _fetch_price(self) -> Decimal | None:
        try:
            if self.adapter is not None:
                data = await self.adapter.get_orderbook(self.symbol)
                ltp = data.get("lastTradePrice")
                if ltp is not None:
                    return Decimal(str(ltp))
            return self.last_price
        except Exception as exc:
            self.errors.append(str(exc))
            self.risk.record_error()
            return None

    def _decide(self, price: Decimal) -> str | None:
        self._tick_count += 1
        if not self._has_position and self._tick_count >= 2:
            return "BUY"
        if self._has_position and self._tick_count >= 6:
            return "SELL"
        return None

    async def _record_risk_event(self, reason: str) -> None:
        async with self.session_factory() as session:
            from app.models.trading import RiskEvent, BotMode
            ev = RiskEvent(
                id=_uid("risk"),
                bot_id=self.bot_id,
                account_id=self.account_id,
                mode=BotMode.DEMO if self.mode == "DEMO" else BotMode.LIVE,
                code="RISK_BLOCK",
                message=reason,
                blocked=True,
            )
            session.add(ev)
            await session.commit()

    async def _heartbeat(self) -> None:
        async with self.session_factory() as session:
            bot = await session.get(TradingBotInstance, self.bot_id)
            if bot is not None:
                bot.last_heartbeat = datetime.now(UTC)
                await session.commit()
