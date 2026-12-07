from __future__ import annotations

import asyncio
import hashlib
import json
import uuid
from datetime import datetime, UTC, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.trading import (
    BotMode,
    BotStatus,
    OrderSide,
    TradingBotInstance,
    TradingSignal,
    TradingPosition,
)
from app.schemas.market_data import CandleData, Timeframe
from app.services.intelligence.base import get_intelligence_bus
from app.services.strategy.adapter import prepare_strategy
from app.services.strategy.base import StrategyBase
from app.services.strategy.capabilities import StrategyEnvironment
from app.services.strategy.contract import DecisionContext, normalize_decisions
from app.services.trading.demo_executor import DemoExecutor
from app.services.trading.events import EventLogger
from app.services.trading.execution import ExecutionService
from app.services.trading.portfolio import PortfolioManager
from app.services.trading.risk import RiskConfig, RiskManager

# module-level portfolio manager shared across runners
PORTFOLIO_MANAGER = PortfolioManager(account_total_capital=Decimal("10000"))


def _uid(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


TIMEFRAME_MAP = {
    "1m": "1",
    "3m": "3",
    "5m": "5",
    "15m": "15",
    "30m": "30",
    "1h": "60",
    "2h": "120",
    "4h": "240",
    "6h": "360",
    "12h": "720",
    "1d": "1D",
}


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
        strategy_name: str = "donchian_breakout",
        strategy_params: dict[str, Any] | None = None,
        risk_config: RiskConfig | None = None,
        adapter: Any = None,
    ) -> None:
        self.bot_id = bot_id
        self.session_factory = session_factory
        self.account_id = account_id
        self.mode = mode
        self.symbol = symbol
        self.timeframe = timeframe
        self.strategy_name = strategy_name
        self.strategy_params = strategy_params or {}
        self.adapter = adapter
        self.risk = RiskManager(risk_config or RiskConfig())
        self.status = BotStatus.STOPPED
        self._task: asyncio.Task | None = None
        self._stop_event = asyncio.Event()
        self.last_price: Decimal | None = None
        self.last_market_ts: datetime | None = None
        self.recent_signals: list[dict[str, Any]] = []
        self.errors: list[str] = []
        self._tick_count: int = 0
        self._has_position: bool = False
        self.strategy_instance: Any = None
        self.strategy_version: str | None = None
        self.strategy_fingerprint: str | None = None
        self.last_decision_reason: str | None = None
        self.portfolio = PORTFOLIO_MANAGER

    @classmethod
    def get(cls, bot_id: str) -> "BotRunner | None":
        return cls._instances.get(bot_id)

    @classmethod
    def register(cls, runner: "BotRunner") -> None:
        cls._instances[runner.bot_id] = runner

    @classmethod
    def all(cls) -> list["BotRunner"]:
        return list(cls._instances.values())

    async def start(self) -> None:
        if self._task is not None and not self._task.done():
            return
        self.status = BotStatus.STARTING
        await self._set_status(BotStatus.STARTING)
        self._stop_event.clear()
        await self._load_strategy()
        # register virtual portfolio
        try:
            self.portfolio.register(
                self.bot_id,
                self.account_id,
                self.mode,
                self.risk.config.max_capital_allocation,
            )
        except Exception:
            pass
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
                if self.strategy_version:
                    bot.strategy_version = self.strategy_version
                if self.strategy_fingerprint:
                    bot.strategy_source_fingerprint = self.strategy_fingerprint
                await session.commit()

    async def _load_strategy(self) -> None:
        name = self.strategy_name
        # alias
        aliases = {
            "donchian": "donchian_agent",
            "donchian_breakout": "donchian_agent",
            "ma": "ma_trend_agent",
            "ma_trend": "ma_trend_agent",
            "meanrev": "mean_reversion_agent",
            "mean_reversion": "mean_reversion_agent",
        }
        name = aliases.get(name, name)
        self.strategy_name = name
        try:
            from app.services.strategy.loader import discover_strategies, trading_registry

            if name not in trading_registry:
                discover_strategies()
            active_registry = trading_registry
            if name not in active_registry:
                # Fall back to the research registry for legacy strategies.
                from app.services.backtest.registry import default_registry

                if name not in default_registry:
                    raise ValueError(f"unknown strategy {name!r}")
                active_registry = default_registry
            if True:
                params = dict(self.strategy_params)
                env = StrategyEnvironment(
                    symbol=self.symbol,
                    timeframe=self.timeframe,
                    instruments=(self.symbol,),
                    input_data=frozenset({"ohlcv", "news", "fundamental"}),
                    available_bars=50,
                )
                prepared = prepare_strategy(name, params, env, registry=active_registry)
                self.strategy_instance = prepared.strategy
                self.strategy_version = getattr(self.strategy_instance, "version", None) or getattr(
                    getattr(self.strategy_instance, "metadata", None), "version", None
                ) or "1.0.0"
                if hasattr(self.strategy_instance, "source_fingerprint"):
                    try:
                        self.strategy_fingerprint = self.strategy_instance.source_fingerprint()
                    except Exception:
                        self.strategy_fingerprint = None
                if self.strategy_fingerprint is None:
                    # fallback hash of class source
                    import inspect, hashlib

                    try:
                        src = inspect.getsource(type(self.strategy_instance))
                        self.strategy_fingerprint = hashlib.sha256(src.encode()).hexdigest()
                    except Exception:
                        self.strategy_fingerprint = None
            else:
                self.strategy_instance = None
        except Exception as exc:
            self.errors.append(f"strategy load failed: {exc}")
            self.strategy_instance = None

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
        corr = _uid("tick")
        price = await self._fetch_price()
        if price is None:
            self.risk.record_error()
            await self._record_risk_event("no market data", corr)
            return
        self.last_price = price
        self.last_market_ts = now
        self.risk.reset_errors()
        self.risk.update_equity(price)

        # fetch candles
        candles = await self._fetch_candles()
        intel_bus = get_intelligence_bus()
        intel_summary = intel_bus.aggregate(self.symbol.replace("USDT", ""), "crypto") if False else intel_bus.aggregate("BTC", "crypto")
        # use symbol base
        base_asset = self.symbol.replace("USDT", "").replace("USD", "")
        intel_summary = intel_bus.aggregate(base_asset, "crypto")
        intel_results = intel_bus.latest(base_asset, "crypto", limit=5)

        # log market data event
        async with self.session_factory() as session:
            ev = EventLogger(session)
            await ev.log(
                event_type="MARKET_DATA",
                bot_id=self.bot_id,
                account_id=self.account_id,
                correlation_id=corr,
                market=self.symbol,
                mode=self.mode,
                strategy_name=self.strategy_name,
                strategy_version=self.strategy_version,
                payload={"price": str(price), "candle_count": len(candles)},
            )
            await session.commit()

        # decision
        side: str | None = None
        reason = "hold"
        confidence = None
        try:
            if self.strategy_instance is not None and hasattr(self.strategy_instance, "decide"):
                context = self._build_context(candles, price, intel_summary)
                decisions = normalize_decisions(self.strategy_instance.decide(context))
                # map first actionable
                for d in decisions:
                    if d.kind.value in ("enter_long",):
                        side = "BUY"
                        reason = d.reason or "enter_long"
                        confidence = d.confidence
                        break
                    if d.kind.value in ("exit_long", "enter_short"):
                        side = "SELL"
                        reason = d.reason or d.kind.value
                        confidence = d.confidence
                        break
                if side is None:
                    reason = decisions[0].reason if decisions else "hold"
            else:
                side = self._decide(price)
                reason = f"{self.strategy_name} placeholder decision"
        except Exception as exc:
            self.errors.append(str(exc))
            self.risk.record_error()
            await self._record_risk_event(f"strategy error: {exc}", corr)
            return

        # log strategy evaluation
        async with self.session_factory() as session:
            ev = EventLogger(session)
            await ev.log(
                event_type="STRATEGY_EVALUATION",
                bot_id=self.bot_id,
                account_id=self.account_id,
                correlation_id=corr,
                market=self.symbol,
                mode=self.mode,
                strategy_name=self.strategy_name,
                strategy_version=self.strategy_version,
                config_ref=self.strategy_params,
                payload={
                    "side": side or "HOLD",
                    "reason": reason,
                    "confidence": confidence,
                    "intelligence": intel_summary,
                },
            )
            # persist signal
            sig = TradingSignal(
                id=_uid("sig"),
                bot_id=self.bot_id,
                symbol=self.symbol,
                signal=side or "HOLD",
                price=price,
                reason=reason,
                acted=False,
            )
            session.add(sig)
            await session.commit()

        self.recent_signals.append({"time": now.isoformat(), "signal": side or "HOLD", "price": str(price), "reason": reason})
        self.recent_signals = self.recent_signals[-50:]
        self.last_decision_reason = reason

        # log intelligence consumed
        if intel_results:
            async with self.session_factory() as session:
                ev = EventLogger(session)
                await ev.log(
                    event_type="INTELLIGENCE_CONSUMED",
                    bot_id=self.bot_id,
                    account_id=self.account_id,
                    correlation_id=corr,
                    market=self.symbol,
                    mode=self.mode,
                    strategy_name=self.strategy_name,
                    strategy_version=self.strategy_version,
                    payload={"count": len(intel_results), "summary": intel_summary},
                )
                await session.commit()

        if side in ("BUY", "SELL") and self.mode == "DEMO":
            qty = Decimal("0.001")
            quote_amount = qty * price
            # risk check
            ok, rreason = self.risk.check_new_order(quote_amount=quote_amount, now=now)
            if not ok:
                await self._record_risk_event(rreason, corr)
                async with self.session_factory() as session:
                    ev = EventLogger(session)
                    await ev.log(
                        event_type="RISK_REJECTED",
                        bot_id=self.bot_id,
                        account_id=self.account_id,
                        correlation_id=corr,
                        market=self.symbol,
                        mode=self.mode,
                        strategy_name=self.strategy_name,
                        strategy_version=self.strategy_version,
                        payload={"reason": rreason},
                    )
                    await session.commit()
                return
            fresh, freason = self.risk.check_market_data_fresh(self.last_market_ts, now)
            if not fresh:
                await self._record_risk_event(freason, corr)
                return
            # virtual portfolio check
            can, pc_reason = self.portfolio.can_allocate(self.bot_id, quote_amount)
            if not can:
                await self._record_risk_event(pc_reason, corr)
                return
            # manual risk override validation for strategy-proposed stop (none here)
            # execution
            try:
                async with self.session_factory() as session:
                    ex = ExecutionService(
                        session,
                        mode=self.mode,
                        account_id=self.account_id,
                        adapter=self.adapter,
                    )
                    order_side = OrderSide.BUY if side == "BUY" else OrderSide.SELL
                    client_order_id = f"{self.bot_id}_{uuid.uuid4().hex[:8]}"
                    order = await ex.execute_market_order(
                        bot_id=self.bot_id,
                        symbol=self.symbol,
                        side=order_side,
                        quantity=qty,
                        market_price=price,
                        client_order_id=client_order_id,
                        risk_config_snapshot=json.dumps(self.risk.config.to_dict(), default=str),
                    )
                    self.risk.record_order(now, quote_amount)
                    self.portfolio.allocate(self.bot_id, quote_amount)
                    if side == "BUY":
                        self._has_position = True
                    else:
                        self._has_position = False
                        # release capital on close (approx)
                        self.portfolio.release(self.bot_id, quote_amount)
                        self.risk.record_fill_result(Decimal("0"), quote_amount)
                    await session.commit()
                    async with self.session_factory() as session2:
                        ev = EventLogger(session2)
                        await ev.log(
                            event_type="ORDER_FILLED" if order.status.value == "FILLED" else "ORDER_SUBMITTED",
                            bot_id=self.bot_id,
                            account_id=self.account_id,
                            correlation_id=corr,
                            market=self.symbol,
                            mode=self.mode,
                            strategy_name=self.strategy_name,
                            strategy_version=self.strategy_version,
                            payload={"order_id": order.id, "status": order.status.value},
                        )
                        await session2.commit()
            except Exception as exc:
                self.errors.append(str(exc))
                self.risk.record_error()
                await self._record_risk_event(f"execution error: {exc}", corr)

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

    async def _fetch_candles(self) -> list[CandleData]:
        try:
            if self.adapter is not None:
                resolution = TIMEFRAME_MAP.get(self.timeframe, "5")
                try:
                    tf = Timeframe(self.timeframe)
                    seconds = tf.seconds
                except ValueError:
                    seconds = 300
                now_ts = int(datetime.now(UTC).timestamp())
                from_ts = now_ts - seconds * 60
                data = await self.adapter.get_ohlcv(
                    self.symbol,
                    resolution,
                    from_ts=from_ts,
                    to_ts=now_ts,
                    countback=50,
                )
                if data.get("s") == "ok" or "t" in data:
                    return self._parse_udf(data, self.symbol, self.timeframe)
        except Exception as exc:
            self.errors.append(str(exc))
        # fallback synthetic
        if self.last_price is not None:
            now = datetime.now(UTC)
            return [
                CandleData(
                    symbol=self.symbol,
                    timeframe=Timeframe(self.timeframe) if self.timeframe in Timeframe._value2member_map_ else Timeframe.M5,
                    open_time=now - timedelta(minutes=5 * (5 - i)),
                    close_time=now - timedelta(minutes=5 * (4 - i)),
                    open=self.last_price,
                    high=self.last_price,
                    low=self.last_price,
                    close=self.last_price,
                    volume=Decimal("0"),
                    quote_volume=Decimal("0"),
                    trade_count=0,
                    taker_buy_base_volume=Decimal("0"),
                    taker_buy_quote_volume=Decimal("0"),
                    is_closed=True,
                )
                for i in range(5)
            ]
        return []

    def _parse_udf(self, data: dict[str, Any], symbol: str, timeframe: str) -> list[CandleData]:
        out: list[CandleData] = []
        try:
            tf = Timeframe(timeframe)
        except ValueError:
            tf = Timeframe.M5
        times = data.get("t", [])
        opens = data.get("o", [])
        highs = data.get("h", [])
        lows = data.get("l", [])
        closes = data.get("c", [])
        vols = data.get("v", [])
        for i, ts in enumerate(times):
            try:
                ot = datetime.fromtimestamp(int(ts), tz=UTC)
                ct = ot + timedelta(seconds=tf.seconds) - timedelta(milliseconds=1)
                out.append(
                    CandleData(
                        symbol=symbol,
                        timeframe=tf,
                        open_time=ot,
                        close_time=ct,
                        open=Decimal(str(opens[i])),
                        high=Decimal(str(highs[i])),
                        low=Decimal(str(lows[i])),
                        close=Decimal(str(closes[i])),
                        volume=Decimal(str(vols[i])) if i < len(vols) else Decimal("0"),
                        quote_volume=Decimal("0"),
                        trade_count=0,
                        taker_buy_base_volume=Decimal("0"),
                        taker_buy_quote_volume=Decimal("0"),
                        is_closed=True,
                    )
                )
            except Exception:
                continue
        return out

    def _build_context(self, candles: list[CandleData], price: Decimal, intel_summary: dict[str, Any]) -> DecisionContext:
        from app.services.strategy.contract import PortfolioView, PositionView

        history = candles if candles else []
        if not history:
            # build minimal
            now = datetime.now(UTC)
            history = []
        bar = history[-1] if history else None
        if bar is None:
            # synthetic bar
            now = datetime.now(UTC)
            bar = CandleData(
                symbol=self.symbol,
                timeframe=Timeframe.M5,
                open_time=now,
                close_time=now,
                open=price,
                high=price,
                low=price,
                close=price,
                volume=Decimal("0"),
                quote_volume=Decimal("0"),
                trade_count=0,
                taker_buy_base_volume=Decimal("0"),
                taker_buy_quote_volume=Decimal("0"),
                is_closed=True,
            )
            history = [bar]
        position = None
        if self._has_position:
            position = PositionView(
                side="long",
                size=Decimal("0.001"),
                entry_price=price,
                unrealized_pnl=Decimal("0"),
            )
        portfolio = PortfolioView(
            equity=price,
            instruments=(self.symbol,),
            open_position_count=1 if self._has_position else 0,
        )
        features = {"intelligence": intel_summary}
        return DecisionContext(
            instrument=self.symbol,
            timeframe=bar.timeframe if hasattr(bar, "timeframe") else Timeframe.M5,
            index=len(history) - 1,
            timestamp=bar.close_time,
            bar=bar,
            history=history,
            equity=price,
            position=position,
            portfolio=portfolio,
            config=self.strategy_params,
            features=features,
            events=(),
            instruments=(self.symbol,),
        )

    def _decide(self, price: Decimal) -> str | None:
        self._tick_count += 1
        if not self._has_position and self._tick_count >= 2:
            return "BUY"
        if self._has_position and self._tick_count >= 6:
            return "SELL"
        return None

    async def _record_risk_event(self, reason: str, correlation_id: str | None = None) -> None:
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
            # event log
            el = EventLogger(session)
            await el.log(
                event_type="RISK_REJECTED",
                bot_id=self.bot_id,
                account_id=self.account_id,
                correlation_id=correlation_id,
                market=self.symbol,
                mode=self.mode,
                strategy_name=self.strategy_name,
                strategy_version=self.strategy_version,
                payload={"reason": reason},
            )
            await session.commit()

    async def _heartbeat(self) -> None:
        async with self.session_factory() as session:
            bot = await session.get(TradingBotInstance, self.bot_id)
            if bot is not None:
                bot.last_heartbeat = datetime.now(UTC)
                await session.commit()


async def recover_running_bots(session_factory, settings) -> None:
    from sqlalchemy import select
    from app.core.config import Settings

    async with session_factory() as session:
        result = await session.execute(
            select(TradingBotInstance).where(
                TradingBotInstance.status == BotStatus.RUNNING,
                TradingBotInstance.mode == BotMode.DEMO,
            )
        )
        bots = result.scalars().all()
    for bot in bots:
        runner = BotRunner.get(bot.id)
        if runner is None:
            adapter = None
            try:
                from app.services.exchange.nobitex import NobitexAdapter

                adapter = NobitexAdapter(base_url=getattr(settings, "nobitex_base_url", "https://apiv2.nobitex.ir"), token=getattr(settings, "nobitex_token", None))
            except Exception:
                adapter = None
            risk_config = None
            if bot.risk_config:
                try:
                    risk_config = RiskConfig.from_dict(json.loads(bot.risk_config))
                except Exception:
                    risk_config = None
            runner = BotRunner(
                bot_id=bot.id,
                session_factory=session_factory,
                account_id=bot.account_id,
                mode=bot.mode.value,
                symbol=bot.symbol,
                timeframe=bot.timeframe,
                strategy_name=bot.strategy_name,
                risk_config=risk_config,
                adapter=adapter,
            )
            BotRunner.register(runner)
            await runner.start()
