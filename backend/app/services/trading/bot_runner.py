from __future__ import annotations

import asyncio
import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import datetime, UTC, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.trading import (
    BotMode,
    BotStatus,
    OrderSide,
    OrderStatus,
    TradingBotInstance,
    TradingEvent,
    TradingOrder,
    TradingPosition,
    TradingSignal,
)
from app.schemas.market_data import CandleData, Timeframe
from app.services.intelligence.base import get_intelligence_bus
from app.services.strategy.adapter import prepare_strategy
from app.services.strategy.capabilities import StrategyEnvironment
from app.services.strategy.contract import (
    DecisionContext,
    DecisionKind,
    PortfolioView,
    PositionView,
    normalize_decisions,
)
from app.services.trading.events import EventLogger
from app.services.trading.execution import ExecutionService
from app.services.trading.portfolio import PortfolioManager
from app.services.trading.risk import RiskConfig, RiskManager
from app.services.trading.simulation import (
    ExecutionAssumptions,
    ExecutionSimConfig,
    OrderBook,
    SymbolRules,
    quantize_down,
)

# module-level portfolio manager shared across runners
PORTFOLIO_MANAGER = PortfolioManager(account_total_capital=Decimal("10000"))

ZERO = Decimal("0")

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

STRATEGY_ALIASES = {
    "donchian": "donchian_agent",
    "donchian_breakout": "donchian_agent",
    "ma": "ma_trend_agent",
    "ma_trend": "ma_trend_agent",
    "meanrev": "mean_reversion_agent",
    "mean_reversion": "mean_reversion_agent",
}


def _uid(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


@dataclass
class PositionState:
    id: str
    quantity: Decimal
    avg_entry_price: Decimal
    entry_fee: Decimal
    opened_at: datetime
    stop_price: Decimal | None = None
    target_price: Decimal | None = None
    trailing_peak: Decimal | None = None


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
        execution_config: ExecutionSimConfig | dict[str, Any] | None = None,
        initial_capital: Decimal | None = None,
        adapter: Any = None,
    ) -> None:
        self.bot_id = bot_id
        self.session_factory = session_factory
        self.account_id = account_id
        self.mode = mode
        self.symbol = symbol
        self.timeframe = timeframe
        self.strategy_name = strategy_name
        self.strategy_impl_name = STRATEGY_ALIASES.get(strategy_name, strategy_name)
        self.strategy_params = dict(strategy_params or {})
        self.initial_capital = Decimal(str(initial_capital)) if initial_capital is not None else Decimal("1000")
        if isinstance(execution_config, ExecutionSimConfig):
            self.execution_config = execution_config
        else:
            self.execution_config = ExecutionSimConfig.from_dict(execution_config)
        self.rules = SymbolRules.for_symbol(symbol)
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
        self.position: PositionState | None = None
        self._realized_total: Decimal = ZERO
        self._position_realized_seen: dict[str, Decimal] = {}
        self._last_bar_open: datetime | None = None
        self._acted_bars: list[str] = []
        self._strategy_restore_state: dict[str, Any] = {}
        self.strategy_instance: Any = None
        self.strategy_version: str | None = None
        self.strategy_fingerprint: str | None = None
        self.last_decision_reason: str | None = None
        #: The last evaluation's path through decision → risk → execution.
        #: Diagnostics only; never used to make a trading decision.
        self.last_pipeline_outcome: dict[str, Any] | None = None
        self.portfolio = PORTFOLIO_MANAGER
        self._last_success: datetime | None = None
        self._last_candle_close: datetime | None = None
        self._candles_ok = False
        self._market_error_streak = 0
        self._strategy_error_streak = 0
        self._recovery_streak = 0
        self._warmup_bars = 20
        self._loop_errors = 0

    # ------------------------------------------------------------ lifecycle

    @property
    def _has_position(self) -> bool:
        """Backward-compatible view used by older tests/dashboards."""
        return self.position is not None and self.position.quantity > ZERO

    @classmethod
    def get(cls, bot_id: str) -> "BotRunner | None":
        return cls._instances.get(bot_id)

    @classmethod
    def register(cls, runner: "BotRunner") -> None:
        cls._instances[runner.bot_id] = runner

    @classmethod
    def all(cls) -> list["BotRunner"]:
        return list(cls._instances.values())

    @classmethod
    def unregister(cls, bot_id: str) -> None:
        cls._instances.pop(bot_id, None)

    def _config_key(self) -> tuple[str, str, str, str]:
        return (self.account_id, self.symbol, self.timeframe, self.strategy_name)

    def _running_duplicate(self) -> str | None:
        for other in self._instances.values():
            if other is self or other._config_key() != self._config_key():
                continue
            if other._task is not None and not other._task.done():
                return other.bot_id
        return None

    async def start(self) -> None:
        if self._task is not None and not self._task.done():
            return
        duplicate = self._running_duplicate()
        if duplicate is not None:
            raise RuntimeError(f"configuration already active in bot {duplicate}")
        async with self.session_factory() as session:
            other = await session.scalar(
                select(TradingBotInstance).where(
                    TradingBotInstance.id != self.bot_id,
                    TradingBotInstance.status == BotStatus.RUNNING,
                    TradingBotInstance.mode == BotMode.DEMO,
                    TradingBotInstance.account_id == self.account_id,
                    TradingBotInstance.symbol == self.symbol,
                    TradingBotInstance.timeframe == self.timeframe,
                    TradingBotInstance.strategy_name == self.strategy_name,
                )
            )
        if other is not None:
            raise RuntimeError(f"configuration already active in bot {other.id}")
        self.status = BotStatus.STARTING
        await self._set_status(BotStatus.STARTING)
        self._stop_event.clear()
        await self._hydrate_from_db()
        await self._load_strategy()
        try:
            self.portfolio.register(
                self.bot_id,
                self.account_id,
                self.mode,
                self.risk.config.max_capital_allocation,
                initial_capital=self.initial_capital,
            )
        except Exception:
            pass
        await self._restore_accounting()
        await self._set_status(BotStatus.RUNNING)
        self._task = asyncio.create_task(self._loop())

    async def stop(self, graceful: bool = True, *, for_shutdown: bool = False) -> None:
        self.status = BotStatus.STOPPING
        self._stop_event.set()
        if self._task is not None:
            try:
                await asyncio.wait_for(self._task, timeout=10)
            except (asyncio.TimeoutError, asyncio.CancelledError):
                self._task.cancel()
        await self._persist_strategy_state()
        if for_shutdown:
            # A process shutdown is not an operator decision. Leave the bot in
            # STOPPING so startup recovery resumes it with its restored state.
            await self._set_status(BotStatus.STOPPING)
        else:
            await self._set_status(BotStatus.STOPPED)

    async def emergency_stop(self) -> None:
        self.risk.halt("emergency stop")
        await self._event(
            "BOT_HALTED",
            payload={"reason": "emergency stop", "manual": True},
        )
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

    # ------------------------------------------------------------ hydration

    async def _hydrate_from_db(self) -> None:
        async with self.session_factory() as session:
            bot = await session.get(TradingBotInstance, self.bot_id)
            if bot is None:
                return
            if bot.strategy_params and not self.strategy_params:
                try:
                    self.strategy_params = json.loads(bot.strategy_params)
                except ValueError:
                    pass
            if bot.risk_config:
                try:
                    self.risk = RiskManager(RiskConfig.from_dict(json.loads(bot.risk_config)))
                except (ValueError, TypeError):
                    pass
            if bot.execution_config:
                try:
                    self.execution_config = ExecutionSimConfig.from_dict(json.loads(bot.execution_config))
                except (ValueError, TypeError):
                    pass
            if bot.initial_capital is not None:
                self.initial_capital = Decimal(str(bot.initial_capital))
            if bot.strategy_state:
                try:
                    state = json.loads(bot.strategy_state)
                except ValueError:
                    state = {}
                raw_bar = state.get("last_evaluated_bar")
                if raw_bar:
                    try:
                        self._last_bar_open = datetime.fromisoformat(raw_bar)
                    except ValueError:
                        self._last_bar_open = None
                self._acted_bars = list(state.get("acted_bars") or [])[-50:]
                self._strategy_restore_state = state.get("strategy") or {}

    async def _load_strategy(self) -> None:
        name = STRATEGY_ALIASES.get(self.strategy_name, self.strategy_name)
        try:
            from app.services.strategy.loader import discover_strategies, trading_registry

            if name not in trading_registry:
                discover_strategies()
            active_registry = trading_registry
            if name not in active_registry:
                from app.services.backtest.registry import default_registry

                if name not in default_registry:
                    raise ValueError(f"unknown strategy {name!r}")
                active_registry = default_registry
            env = StrategyEnvironment(
                symbol=self.symbol,
                timeframe=self.timeframe,
                instruments=(self.symbol,),
                input_data=frozenset({"ohlcv", "news", "fundamental"}),
                available_bars=250,
            )
            prepared = prepare_strategy(name, dict(self.strategy_params), env, registry=active_registry)
            self.strategy_instance = prepared.strategy
            self.strategy_impl_name = name
            self.strategy_version = (
                getattr(self.strategy_instance, "version", None)
                or getattr(getattr(self.strategy_instance, "metadata", None), "version", None)
                or "1.0.0"
            )
            caps = getattr(self.strategy_instance, "capabilities", None)
            self._warmup_bars = int(getattr(caps, "warmup_bars", 20) or 20)
            if hasattr(self.strategy_instance, "source_fingerprint"):
                try:
                    self.strategy_fingerprint = self.strategy_instance.source_fingerprint()
                except Exception:
                    self.strategy_fingerprint = None
            if self.strategy_fingerprint is None:
                try:
                    import inspect

                    src = inspect.getsource(type(self.strategy_instance))
                    self.strategy_fingerprint = hashlib.sha256(src.encode()).hexdigest()
                except Exception:
                    self.strategy_fingerprint = None
            if self._strategy_restore_state and hasattr(self.strategy_instance, "restore_state"):
                try:
                    self.strategy_instance.restore_state(self._strategy_restore_state)
                except Exception:
                    pass
        except Exception as exc:
            self.errors.append(f"strategy load failed: {exc}")
            self.strategy_instance = None

    async def _restore_accounting(self) -> None:
        async with self.session_factory() as session:
            stmt = select(TradingPosition).where(
                TradingPosition.bot_id == self.bot_id,
                TradingPosition.mode == BotMode(self.mode),
            )
            positions = list((await session.execute(stmt)).scalars().all())
        open_positions = [p for p in positions if p.closed_at is None]
        closed = [p for p in positions if p.closed_at is not None]
        realized = sum(
            (p.net_pnl if p.net_pnl is not None else p.realized_pnl) or ZERO for p in closed
        ) + sum((p.realized_pnl or ZERO) for p in open_positions)
        fees = sum(((p.entry_fee or ZERO) + (p.exit_fee or ZERO)) for p in positions)
        position = open_positions[0] if open_positions else None
        self._realized_total = realized
        self._position_realized_seen = (
            {position.id: position.realized_pnl or ZERO} if position is not None else {}
        )
        if position is not None:
            self.position = PositionState(
                id=position.id,
                quantity=position.quantity,
                avg_entry_price=position.avg_entry_price,
                entry_fee=position.entry_fee or ZERO,
                opened_at=position.opened_at,
                stop_price=position.stop_price,
                target_price=position.target_price,
            )
        else:
            self.position = None
        self.portfolio.register(
            self.bot_id,
            self.account_id,
            self.mode,
            self.risk.config.max_capital_allocation,
            initial_capital=self.initial_capital,
        )
        self.portfolio.restore(
            self.bot_id,
            position=position,
            realized_pnl=realized,
            fees=fees,
            last_price=self.last_price,
        )
        allocated = (
            position.quantity * position.avg_entry_price if position is not None else ZERO
        )
        self.risk.sync_position(allocated_capital=allocated, is_open=position is not None)
        self.risk.update_equity(self.equity())

    # ---------------------------------------------------------------- loop

    async def _loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                await self._tick()
                self._loop_errors = 0
            except Exception as exc:
                import traceback

                self._loop_errors += 1
                detail = traceback.format_exc()[-4000:]
                self.errors.append(f"tick error: {exc}")
                self.risk.record_error()
                if self._loop_errors >= self.risk.config.max_consecutive_errors:
                    self.status = BotStatus.ERROR
                    await self._set_status(BotStatus.ERROR)
                    await self._event(
                        "BOT_ERROR", payload={"error": str(exc), "traceback": detail, "fatal": True}
                    )
                    return
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=5)
            except asyncio.TimeoutError:
                pass

    async def _tick(self) -> None:
        now = datetime.now(UTC)
        corr = _uid("tick")
        book, price = await self._fetch_market_snapshot()
        if book is None or price is None:
            await self._market_data_failed("no market data from exchange", corr)
            return

        self.last_price = price
        # Prefer the venue's own order-book timestamp: a frozen book must count
        # as stale even if we received it a moment ago.
        self.last_market_ts = book.updated_at or now
        self._last_success = now
        self._market_error_streak = 0
        self.portfolio.mark_to_market(self.bot_id, price)
        self.risk.update_equity(self.equity())
        self.risk.reset_errors()

        # Safe recovery after a temporary outage: a few clean ticks resume a
        # bot that was halted only for repeated market-data failures.
        if self.risk.state.trading_halted and (self.risk.state.halt_reason or "").startswith("repeated"):
            self._recovery_streak += 1
            if self._recovery_streak >= 3:
                self.risk.resume()
                self._recovery_streak = 0
                await self._event("BOT_RESUMED", payload={"reason": "market data restored"})
        elif not self.risk.state.trading_halted:
            self._recovery_streak = 0

        # Resting orders and bracket exits always use the fresh snapshot.
        await self._process_pending_orders(book, corr)

        candles = await self._fetch_candles()
        if candles:
            fresh, stale_reason = self._candles_fresh(candles, now)
            if not fresh:
                await self._market_data_failed(stale_reason, corr, partial=True)
            else:
                last_bar = candles[-1]
                self._candles_ok = True
                self._last_candle_close = last_bar.close_time
                if self._last_bar_open is None or last_bar.open_time > self._last_bar_open:
                    # Mark the bar before evaluating so a mid-evaluation failure
                    # cannot replay the same decision on every tick.
                    self._last_bar_open = last_bar.open_time
                    await self._persist_strategy_state()
                    await self._evaluate(last_bar, candles, book, corr)
                    await self._persist_strategy_state()
        else:
            self._candles_ok = False
            await self._market_data_failed("no candles from exchange", corr, partial=True)

        await self._check_bracket_exits(book, price, corr)
        await self._heartbeat()

    # -------------------------------------------------------- market data

    async def _fetch_market_snapshot(self) -> tuple[OrderBook | None, Decimal | None]:
        if self.adapter is None:
            return None, None
        try:
            data = await self.adapter.get_orderbook(self.symbol)
        except Exception as exc:
            self.errors.append(f"orderbook: {exc}")
            return None, None
        book = OrderBook.from_nobitex(data)
        if book is None:
            return None, None
        price = book.mid or book.last
        if price is None or price <= 0:
            return None, None
        return book, price

    async def _fetch_candles(self) -> list[CandleData]:
        if self.adapter is None:
            return []
        try:
            resolution = TIMEFRAME_MAP.get(self.timeframe)
            if resolution is None:
                return []
            seconds = self._timeframe_seconds()
            now_ts = int(datetime.now(UTC).timestamp())
            from_ts = now_ts - seconds * 260
            data = await self.adapter.get_ohlcv(
                self.symbol,
                resolution,
                from_ts=from_ts,
                to_ts=now_ts,
                countback=250,
            )
            if data.get("s") == "ok" or "t" in data:
                return self._parse_udf(data, self.symbol, self.timeframe)
        except Exception as exc:
            self.errors.append(f"candles: {exc}")
        return []

    def _timeframe_seconds(self) -> int:
        try:
            return Timeframe(self.timeframe).seconds
        except ValueError:
            return 3600

    def _candles_fresh(self, candles: list[CandleData], now: datetime) -> tuple[bool, str]:
        if len(candles) < self._warmup_bars + 2:
            return False, f"insufficient candles ({len(candles)} < {self._warmup_bars + 2})"
        last = candles[-1]
        age = (now - _aware(last.close_time)).total_seconds()
        max_age = self._timeframe_seconds() * 2 + 300
        if age > max_age:
            return False, f"stale candles: last close {int(age)}s ago (limit {max_age}s)"
        if age < -self._timeframe_seconds():
            return False, "candle timestamps in the future"
        return True, ""

    def _parse_udf(self, data: dict[str, Any], symbol: str, timeframe: str) -> list[CandleData]:
        out: list[CandleData] = []
        try:
            tf = Timeframe(timeframe)
        except ValueError:
            tf = Timeframe.H1
        times = data.get("t", [])
        opens = data.get("o", [])
        highs = data.get("h", [])
        lows = data.get("l", [])
        closes = data.get("c", [])
        vols = data.get("v", [])
        now = datetime.now(UTC)
        seen: set[int] = set()
        for i, ts in enumerate(times):
            try:
                raw_ts = int(ts)
                if raw_ts in seen:
                    continue
                seen.add(raw_ts)
                ot = datetime.fromtimestamp(raw_ts, tz=UTC)
                ct = ot + timedelta(seconds=tf.seconds) - timedelta(milliseconds=1)
                is_closed = ct <= now
                # A strategy must never decide on the bar that is still forming:
                # its high/low/close change until the timeframe actually ends.
                # The exchange returns that bar as the last element, so drop it
                # rather than letting it leak into history or features.
                if not is_closed:
                    continue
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
                        volume=Decimal(str(vols[i])) if i < len(vols) else ZERO,
                        quote_volume=ZERO,
                        trade_count=0,
                        taker_buy_base_volume=ZERO,
                        taker_buy_quote_volume=ZERO,
                        is_closed=is_closed,
                    )
                )
            except (ValueError, TypeError, IndexError):
                continue
        out.sort(key=lambda c: c.open_time)
        return out

    async def _market_data_failed(self, reason: str, corr: str, *, partial: bool = False) -> None:
        self._market_error_streak += 1
        self.risk.record_error()
        health = "STALE" if partial and self.last_price is not None else "ERROR"
        if self._market_error_streak == 1 or self._market_error_streak % 10 == 0:
            await self._event(
                "MARKET_DATA_UNAVAILABLE",
                correlation_id=corr,
                payload={
                    "reason": reason,
                    "consecutive_failures": self._market_error_streak,
                    "health": health,
                    "trading": "blocked",
                },
            )
        if self._market_error_streak >= self.risk.config.max_consecutive_errors:
            if not self.risk.state.trading_halted:
                self.risk.halt("repeated market data errors")
                await self._event(
                    "BOT_HALTED",
                    correlation_id=corr,
                    payload={
                        "reason": "repeated market data errors",
                        "consecutive_failures": self._market_error_streak,
                    },
                )

    # ------------------------------------------------------------ evaluation

    async def _evaluate(
        self,
        bar: CandleData,
        candles: list[CandleData],
        book: OrderBook,
        corr: str,
    ) -> None:
        if self.strategy_instance is None or not hasattr(self.strategy_instance, "decide"):
            await self._event("STRATEGY_ERROR", correlation_id=corr, payload={"reason": "strategy not loaded"})
            return
        price = self.last_price or bar.close
        intel_bus = get_intelligence_bus()
        base_asset = self.symbol.replace("USDT", "").replace("USD", "")
        intel_summary = intel_bus.aggregate(base_asset, "crypto")
        intel_results = intel_bus.latest(base_asset, "crypto", limit=10)
        intel_refs = [
            {
                "agent_id": r.agent_id,
                "fingerprint": r.fingerprint(),
                "source_url": r.source_url,
                "observed_at": r.observed_at.isoformat(),
                "data_freshness": r.data_freshness,
            }
            for r in intel_results
        ]
        features = self._feature_snapshot(candles, book, intel_summary)
        context = self._build_context(candles, price, intel_summary, book)
        try:
            decisions = normalize_decisions(self.strategy_instance.decide(context))
        except Exception as exc:
            self._strategy_error_streak += 1
            self.errors.append(f"strategy error: {exc}")
            await self._event(
                "STRATEGY_ERROR",
                correlation_id=corr,
                payload={"error": str(exc), "candle": bar.open_time.isoformat()},
            )
            if self._strategy_error_streak >= self.risk.config.max_consecutive_errors:
                self.risk.halt("repeated strategy errors")
                await self._event("BOT_HALTED", payload={"reason": "repeated strategy errors"})
            return
        self._strategy_error_streak = 0

        actionable = None
        for decision in decisions:
            if decision.kind in (DecisionKind.ENTER_LONG, DecisionKind.EXIT_LONG, DecisionKind.ENTER_SHORT, DecisionKind.EXIT_SHORT):
                actionable = decision
                break
        reason = (actionable or decisions[0]).reason if decisions else "hold"
        self.last_decision_reason = reason

        decision_side = None
        if actionable is not None:
            if actionable.kind == DecisionKind.ENTER_LONG:
                decision_side = "BUY"
            elif actionable.kind in (DecisionKind.EXIT_LONG, DecisionKind.ENTER_SHORT):
                decision_side = "SELL"

        decision_kind = (actionable or decisions[0]).kind.value if decisions else "hold"
        self._set_pipeline_outcome(
            decision=decision_kind,
            side=decision_side,
            actionable=actionable is not None,
            stage="decision",
            outcome="pending" if decision_side else "hold",
            reason=reason,
        )

        payload = {
            "market": {
                "symbol": self.symbol,
                "timeframe": self.timeframe,
                "price_source": "nobitex",
            },
            "candle": {
                "open_time": bar.open_time.isoformat(),
                "close_time": bar.close_time.isoformat(),
                "open": str(bar.open),
                "high": str(bar.high),
                "low": str(bar.low),
                "close": str(bar.close),
                "volume": str(bar.volume),
                "is_closed": bar.is_closed,
                "source": "nobitex_udf",
            },
            "market_snapshot": book.top(),
            "decision": {
                "kind": (actionable or decisions[0]).kind.value if decisions else "hold",
                "side": decision_side,
                "reason": reason,
                "confidence": (actionable or decisions[0]).confidence if decisions else None,
                "stop_price": str((actionable or decisions[0]).stop_price) if decisions and (actionable or decisions[0]).stop_price else None,
                "target_price": str((actionable or decisions[0]).target_price) if decisions and (actionable or decisions[0]).target_price else None,
            },
            "features": features,
            "config": self.strategy_params,
            "position": self._position_payload(),
            "equity": str(self.equity()),
            "intelligence": {"summary": intel_summary, "consumed": intel_refs},
            "warmup_bars": self._warmup_bars,
        }
        await self._event(
            "STRATEGY_EVALUATION",
            correlation_id=corr,
            config_ref=self.strategy_params,
            payload=payload,
        )
        self.recent_signals.append(
            {
                "time": datetime.now(UTC).isoformat(),
                "signal": decision_side or "HOLD",
                "price": str(price),
                "reason": reason,
                "candle": bar.open_time.isoformat(),
            }
        )
        self.recent_signals = self.recent_signals[-50:]

        acted = False
        if decision_side == "BUY":
            acted = await self._try_enter(bar, actionable, price, book, corr)
        elif decision_side == "SELL":
            if self.position is not None:
                acted = await self._close_position(
                    "strategy_exit", book, corr, client_scope="exit"
                )
            else:
                self._set_pipeline_outcome(
                    decision=decision_kind,
                    side="SELL",
                    actionable=True,
                    stage="execution",
                    outcome="skipped",
                    reason="no open position to exit",
                )

        if decision_side is not None:
            # One compact outcome per actionable decision. HOLD bars already
            # explain themselves through STRATEGY_EVALUATION.
            await self._event(
                "SIGNAL_OUTCOME",
                correlation_id=corr,
                config_ref=self.strategy_params,
                payload=self.last_pipeline_outcome,
            )

        await self._save_signal(bar, decision_side or "HOLD", price, reason, acted)
        if acted:
            self._remember_acted(bar, decision_side or "HOLD")
            await self._persist_strategy_state()

    async def _try_enter(
        self,
        bar: CandleData,
        decision: Any,
        price: Decimal,
        book: OrderBook,
        corr: str,
    ) -> bool:
        if self.position is not None:
            await self._event(
                "ORDER_SKIPPED",
                correlation_id=corr,
                payload={"reason": "position already open", "side": "BUY"},
            )
            self._set_pipeline_outcome(
                decision="enter_long",
                side="BUY",
                actionable=True,
                stage="precheck",
                outcome="skipped",
                reason="position already open",
            )
            return False
        if await self._has_pending_entry():
            await self._event("ORDER_SKIPPED", correlation_id=corr, payload={"reason": "entry already pending"})
            self._set_pipeline_outcome(
                decision="enter_long",
                side="BUY",
                actionable=True,
                stage="precheck",
                outcome="skipped",
                reason="entry already pending",
            )
            return False
        if self._bar_acted(bar, "BUY"):
            self._set_pipeline_outcome(
                decision="enter_long",
                side="BUY",
                actionable=True,
                stage="precheck",
                outcome="skipped",
                reason="entry already acted on this bar",
            )
            return False
        if self.risk.state.trading_halted:
            await self._record_risk_event("trading halted: " + (self.risk.state.halt_reason or ""), corr)
            self._set_pipeline_outcome(
                decision="enter_long",
                side="BUY",
                actionable=True,
                stage="risk",
                outcome="blocked",
                reason="trading halted: " + (self.risk.state.halt_reason or ""),
            )
            return False

        equity = self.equity()
        stop_pct = self.risk.config.stop_loss_pct
        risk_budget = equity * self.risk.config.risk_per_trade
        if stop_pct and stop_pct > 0:
            notional = risk_budget / (stop_pct / Decimal("100"))
        else:
            notional = risk_budget
        room = max(ZERO, self.risk.config.max_capital_allocation - _allocated(self.portfolio, self.bot_id))
        notional = min(notional, self.risk.config.max_quote_per_trade, room, max(equity, ZERO))
        quantity = quantize_down(notional / price, self.rules.quantity_step)
        quote_amount = quantity * price
        if quantity <= ZERO or quote_amount < self.rules.min_notional:
            await self._event(
                "ORDER_SKIPPED",
                correlation_id=corr,
                payload={"reason": "calculated quantity below minimum", "notional": str(notional)},
            )
            self._set_pipeline_outcome(
                decision="enter_long",
                side="BUY",
                actionable=True,
                stage="sizing",
                outcome="skipped",
                reason="calculated quantity below minimum",
                notional=str(notional),
                min_notional=str(self.rules.min_notional),
            )
            return False

        ok, rreason = self.risk.check_new_order(quote_amount=quote_amount, now=datetime.now(UTC))
        fresh, freason = self.risk.check_market_data_fresh(self.last_market_ts, datetime.now(UTC))
        if not ok or not fresh:
            block_reason = rreason or freason
            await self._record_risk_event(block_reason, corr)
            self._set_pipeline_outcome(
                decision="enter_long",
                side="BUY",
                actionable=True,
                stage="risk",
                outcome="blocked",
                reason=block_reason,
                quote_amount=str(quote_amount),
            )
            return False
        can, pc_reason = self.portfolio.can_allocate(self.bot_id, quote_amount)
        if not can:
            await self._record_risk_event(pc_reason, corr)
            self._set_pipeline_outcome(
                decision="enter_long",
                side="BUY",
                actionable=True,
                stage="risk",
                outcome="blocked",
                reason=pc_reason,
                quote_amount=str(quote_amount),
            )
            return False

        order_type = self.execution_config.default_order_type.lower()
        client_order_id = self._client_order_id(bar, "buy")
        async with self.session_factory() as session:
            execution = ExecutionService(
                session,
                mode=self.mode,
                account_id=self.account_id,
                adapter=self.adapter,
                execution_config=self.execution_config,
                rules=self.rules,
            )
            self.risk.record_order_submitted(datetime.now(UTC))
            if order_type == "limit":
                offset = self.execution_config.limit_offset_bps / Decimal("10000")
                limit_price = price * (Decimal("1") - offset)
                result = await execution.submit_limit_order(
                    bot_id=self.bot_id,
                    symbol=self.symbol,
                    side=OrderSide.BUY,
                    quantity=quantity,
                    limit_price=limit_price,
                    reference_price=price,
                    client_order_id=client_order_id,
                    risk_config_snapshot=json.dumps(self.risk.config.to_dict(), default=str),
                    orderbook=book,
                    correlation_id=corr,
                )
            else:
                result = await execution.submit_market_order(
                    bot_id=self.bot_id,
                    symbol=self.symbol,
                    side=OrderSide.BUY,
                    quantity=quantity,
                    market_price=price,
                    client_order_id=client_order_id,
                    risk_config_snapshot=json.dumps(self.risk.config.to_dict(), default=str),
                    orderbook=book,
                    correlation_id=corr,
                )
            await session.commit()
        acted = await self._after_execution(result, book, corr, entry_side=True)
        if acted:
            outcome, outcome_reason = "acted", (result.note or "order filled")
        else:
            outcome, outcome_reason = "rejected", (
                result.note or result.order.error or "execution rejected"
            )
        self._set_pipeline_outcome(
            decision="enter_long",
            side="BUY",
            actionable=True,
            stage="execution",
            outcome=outcome,
            reason=outcome_reason,
            order_id=result.order.id,
            client_order_id=result.order.client_order_id,
            order_status=result.order.status.value,
            quantity=str(quantity),
            quote_amount=str(quote_amount),
            filled_quantity=str(result.filled_quantity),
        )
        return acted

    async def _close_position(
        self,
        reason: str,
        book: OrderBook,
        corr: str,
        *,
        client_scope: str,
    ) -> bool:
        # Only a strategy-driven exit updates the evaluation diagnostic; bracket
        # exits happen after evaluation and must not overwrite its outcome.
        diagnose = client_scope == "exit"

        def _outcome(outcome: str, why: str, **extra: Any) -> None:
            if diagnose:
                self._set_pipeline_outcome(
                    decision="exit_long",
                    side="SELL",
                    actionable=True,
                    stage="execution",
                    outcome=outcome,
                    reason=why,
                    **extra,
                )

        if self.position is None or self.position.quantity <= ZERO:
            _outcome("skipped", "no open position to exit")
            return False
        if await self._has_pending_exit():
            _outcome("skipped", "exit already pending")
            return False
        bar_key = self._last_bar_open or datetime.now(UTC)
        if (
            client_scope == "exit"
            and self._bar_acted_key(bar_key.isoformat(), "SELL") in self._acted_bars
        ):
            _outcome("skipped", "exit already acted on this bar")
            return False

        # Record the intended exit reason before the simulator closes the row.
        async with self.session_factory() as session:
            row = await session.get(TradingPosition, self.position.id)
            if row is None or row.closed_at is not None:
                await self._restore_position_from_db()
                _outcome("skipped", "position already closed")
                return False
            row.exit_reason = reason
            await session.commit()
            quantity = row.quantity

        price = self.last_price or (book.mid if book else None)
        if price is None:
            _outcome("skipped", "no execution price available")
            return False
        client_order_id = self._client_order_id(bar_key, f"sell_{reason}")
        async with self.session_factory() as session:
            execution = ExecutionService(
                session,
                mode=self.mode,
                account_id=self.account_id,
                adapter=self.adapter,
                execution_config=self.execution_config,
                rules=self.rules,
            )
            self.risk.record_order_submitted(datetime.now(UTC))
            result = await execution.submit_market_order(
                bot_id=self.bot_id,
                symbol=self.symbol,
                side=OrderSide.SELL,
                quantity=quantity,
                market_price=price,
                client_order_id=client_order_id,
                risk_config_snapshot=json.dumps(self.risk.config.to_dict(), default=str),
                orderbook=book,
                correlation_id=corr,
            )
            await session.commit()
        acted = await self._after_execution(
            result, book, corr, entry_side=False, position_id=self.position.id
        )
        if acted:
            outcome, outcome_reason = "acted", (result.note or "position closed")
        else:
            outcome, outcome_reason = "rejected", (
                result.note or result.order.error or "execution rejected"
            )
        _outcome(
            outcome,
            outcome_reason,
            order_id=result.order.id,
            client_order_id=result.order.client_order_id,
            order_status=result.order.status.value,
            quantity=str(quantity),
            filled_quantity=str(result.filled_quantity),
        )
        return acted

    async def _process_pending_orders(self, book: OrderBook, corr: str) -> None:
        if self.mode != "DEMO":
            return
        async with self.session_factory() as session:
            execution = ExecutionService(
                session,
                mode=self.mode,
                account_id=self.account_id,
                adapter=self.adapter,
                execution_config=self.execution_config,
                rules=self.rules,
            )
            results = await execution.process_open_orders(
                bot_id=self.bot_id,
                orderbook=book,
                correlation_id=corr,
                block_entries=self.risk.state.trading_halted,
            )
            await session.commit()
        for result in results:
            await self._after_execution(
                result, book, corr, entry_side=result.order.side == OrderSide.BUY
            )

    async def _after_execution(
        self,
        result: Any,
        book: OrderBook,
        corr: str,
        *,
        entry_side: bool,
        position_id: str | None = None,
    ) -> bool:
        order: TradingOrder = result.order
        if result.rejected:
            return False
        if result.filled_quantity <= ZERO:
            # A resting order is a valid action even though nothing filled yet.
            return order.status == OrderStatus.SUBMITTED
        await self._restore_position_from_db()
        if entry_side:
            await self._ensure_brackets(order)
            self.risk.sync_position(
                allocated_capital=_allocated(self.portfolio, self.bot_id),
                is_open=self.position is not None,
            )
            await self._event(
                "POSITION_OPENED" if self.position is not None else "ORDER_PARTIALLY_FILLED",
                correlation_id=corr,
                payload={
                    "order_id": order.id,
                    "client_order_id": order.client_order_id,
                    "filled_quantity": str(result.filled_quantity),
                    "average_price": str(result.average_price) if result.average_price else None,
                    "fee": str(result.fee),
                    "fee_role": result.fee_role,
                    "partial": result.partial,
                    "position": self._position_payload(),
                },
            )
        else:
            await self._record_close(order, result, corr, position_id=position_id)
        return True

    async def _ensure_brackets(self, order: TradingOrder) -> None:
        if self.position is None:
            return
        if self.position.stop_price is not None and self.position.target_price is not None:
            return
        entry = self.position.avg_entry_price
        stop_pct = self.risk.config.stop_loss_pct
        tp_pct = self.risk.config.take_profit_pct
        stop = entry * (Decimal("1") - stop_pct / Decimal("100")) if stop_pct else None
        target = entry * (Decimal("1") + tp_pct / Decimal("100")) if tp_pct else None
        async with self.session_factory() as session:
            row = await session.get(TradingPosition, self.position.id)
            if row is not None:
                if stop is not None and row.stop_price is None:
                    row.stop_price = stop
                if target is not None and row.target_price is None:
                    row.target_price = target
                await session.commit()
        self.position.stop_price = self.position.stop_price or stop
        self.position.target_price = self.position.target_price or target
        await self._event(
            "POSITION_BRACKETS_SET",
            payload={
                "position_id": self.position.id,
                "entry_price": str(entry),
                "stop_price": str(self.position.stop_price) if self.position.stop_price else None,
                "target_price": str(self.position.target_price) if self.position.target_price else None,
                "stop_loss_pct": str(stop_pct) if stop_pct else None,
                "take_profit_pct": str(tp_pct) if tp_pct else None,
                "order_id": order.id,
            },
        )

    async def _record_close(
        self,
        order: TradingOrder,
        result: Any,
        corr: str,
        *,
        position_id: str | None = None,
    ) -> None:
        async with self.session_factory() as session:
            row = await session.get(TradingPosition, position_id) if position_id else None
            if row is None:
                row = await session.scalar(
                    select(TradingPosition).where(
                        TradingPosition.bot_id == self.bot_id,
                    ).order_by(TradingPosition.updated_at.desc()).limit(1)
                )
            if row is None:
                return
            closed = row.closed_at is not None
            realized = row.net_pnl if closed and row.net_pnl is not None else row.realized_pnl
            payload = {
                "order_id": order.id,
                "position_id": row.id,
                "entry_price": str(row.avg_entry_price),
                "exit_price": str(row.exit_price) if row.exit_price else str(result.average_price),
                "quantity": str(row.quantity),
                "gross_pnl": str(row.gross_pnl) if row.gross_pnl is not None else None,
                "entry_fee": str(row.entry_fee),
                "exit_fee": str(row.exit_fee),
                "net_pnl": str(row.net_pnl) if row.net_pnl is not None else str(realized),
                "holding_seconds": row.holding_seconds,
                "exit_reason": row.exit_reason,
                "remaining_quantity": str(row.quantity),
                "fees_total": str((row.entry_fee or ZERO) + (row.exit_fee or ZERO)),
                "closed": closed,
                "strategy": {
                    "name": self.strategy_name,
                    "version": self.strategy_version,
                    "params": self.strategy_params,
                },
                "simulation": ExecutionAssumptions(
                    self.execution_config, self.rules
                ).as_dict(),
            }
            await session.commit()
        cumulative = realized
        seen = self._position_realized_seen.get(row.id, ZERO)
        delta = cumulative - seen
        self._position_realized_seen[row.id] = cumulative
        # ``net_pnl`` is the full result of the completed trade while
        # ``realized_pnl`` accumulates across partial exits. Track what has
        # already been recognised so the bot-wide total never overwrites
        # earlier closed trades.
        self._realized_total += delta
        self.portfolio.record_realized(self.bot_id, delta, result.fee)
        await self._restore_position_from_db()
        self.risk.sync_position(
            allocated_capital=_allocated(self.portfolio, self.bot_id),
            is_open=self.position is not None,
            realized_delta=delta,
        )
        await self._event(
            "TRADE_CLOSED" if closed else "POSITION_REDUCED",
            correlation_id=corr,
            config_ref=self.strategy_params,
            payload=payload,
        )

    async def _check_bracket_exits(self, book: OrderBook, price: Decimal, corr: str) -> None:
        # Protective exits must still run while trading is halted: a halt
        # blocks new entries, not the liquidation of an existing position.
        if self.position is None:
            return
        stop = self.position.stop_price
        target = self.position.target_price
        brackets_changed = False
        if stop is None and self.risk.config.stop_loss_pct:
            stop = self.position.avg_entry_price * (
                Decimal("1") - self.risk.config.stop_loss_pct / Decimal("100")
            )
            self.position.stop_price = stop
            brackets_changed = True
        if target is None and self.risk.config.take_profit_pct:
            target = self.position.avg_entry_price * (
                Decimal("1") + self.risk.config.take_profit_pct / Decimal("100")
            )
            self.position.target_price = target
            brackets_changed = True
        if brackets_changed:
            async with self.session_factory() as session:
                row = await session.get(TradingPosition, self.position.id)
                if row is not None and row.closed_at is None:
                    row.stop_price = stop
                    row.target_price = target
                    await session.commit()
        trail_pct = self.risk.config.trailing_stop_pct if self.risk.config.trailing_stop else None
        if trail_pct and trail_pct > 0:
            peak = self.position.trailing_peak or self.position.avg_entry_price
            peak = max(peak, price)
            self.position.trailing_peak = peak
            trail = peak * (Decimal("1") - trail_pct / Decimal("100"))
            if stop is None or trail > stop:
                stop = trail
                self.position.stop_price = trail
                async with self.session_factory() as session:
                    row = await session.get(TradingPosition, self.position.id)
                    if row is not None and row.closed_at is None:
                        row.stop_price = trail
                        await session.commit()
        if stop is not None and price <= stop:
            reason = "trailing_stop" if trail_pct else "stop_loss"
            await self._close_position(reason, book, corr, client_scope="bracket")
        elif target is not None and price >= target:
            await self._close_position("take_profit", book, corr, client_scope="bracket")

    # ------------------------------------------------------------- context

    def _build_context(
        self,
        candles: list[CandleData],
        price: Decimal,
        intel_summary: dict[str, Any],
        book: OrderBook | None,
    ) -> DecisionContext:
        bar = candles[-1]
        position_view = None
        if self.position is not None and self.position.quantity > ZERO:
            unrealized = (
                (price - self.position.avg_entry_price) * self.position.quantity
                - self.position.entry_fee
            )
            position_view = PositionView(
                side="long",
                size=self.position.quantity,
                entry_price=self.position.avg_entry_price,
                unrealized_pnl=unrealized,
                stop_price=self.position.stop_price,
                target_price=self.position.target_price,
            )
        portfolio = PortfolioView(
            equity=self.equity(),
            instruments=(self.symbol,),
            open_position_count=1 if position_view is not None else 0,
        )
        features = self._feature_snapshot(candles, book, intel_summary)
        return DecisionContext(
            instrument=self.symbol,
            timeframe=bar.timeframe,
            index=len(candles) - 1,
            timestamp=bar.close_time,
            bar=bar,
            history=candles,
            equity=self.equity(),
            position=position_view,
            portfolio=portfolio,
            config=self.strategy_params,
            features=features,
            events=(),
            instruments=(self.symbol,),
        )

    def _feature_snapshot(
        self, candles: list[CandleData], book: OrderBook | None, intel_summary: dict[str, Any]
    ) -> dict[str, Any]:
        closes = [c.close for c in candles]

        def sma(period: int) -> Decimal | None:
            if len(closes) < period:
                return None
            return sum(closes[-period:], ZERO) / Decimal(period)

        window = candles[-21:-1] if len(candles) > 21 else candles[:-1]
        features: dict[str, Any] = {
            "last_close": str(closes[-1]),
            "sma_5": _str_or_none(sma(5)),
            "sma_20": _str_or_none(sma(20)),
            "donchian_high_20": str(max(c.high for c in window)) if window else None,
            "donchian_low_20": str(min(c.low for c in window)) if window else None,
            "intelligence": intel_summary,
            "orderbook": book.top() if book is not None else None,
            "simulated_execution": self.execution_config.to_dict(),
        }
        sma20 = sma(20)
        if sma20 and sma20 > 0:
            features["deviation_from_sma20_pct"] = str(
                round((closes[-1] - sma20) / sma20 * Decimal("100"), 4)
            )
        return features

    def _position_payload(self) -> dict[str, Any] | None:
        if self.position is None:
            return None
        return {
            "position_id": self.position.id,
            "quantity": str(self.position.quantity),
            "entry_price": str(self.position.avg_entry_price),
            "entry_fee": str(self.position.entry_fee),
            "stop_price": str(self.position.stop_price) if self.position.stop_price else None,
            "target_price": str(self.position.target_price) if self.position.target_price else None,
            "opened_at": self.position.opened_at.isoformat(),
        }

    def equity(self) -> Decimal:
        vp = self.portfolio.get(self.bot_id)
        if vp is not None:
            return vp.equity
        unrealized = ZERO
        if self.position is not None and self.last_price is not None:
            unrealized = (
                (self.last_price - self.position.avg_entry_price) * self.position.quantity
                - self.position.entry_fee
            )
        return self.initial_capital + self._realized_total + unrealized

    # --------------------------------------------------------------- helpers

    async def _restore_position_from_db(self) -> None:
        async with self.session_factory() as session:
            row = await session.scalar(
                select(TradingPosition).where(
                    TradingPosition.bot_id == self.bot_id,
                    TradingPosition.mode == BotMode(self.mode),
                    TradingPosition.closed_at.is_(None),
                )
            )
        if row is None:
            if self.position is not None:
                self.portfolio.update_position(
                    self.bot_id, quantity=ZERO, avg_entry_price=ZERO, entry_fee=ZERO
                )
            self.position = None
            return
        self.position = PositionState(
            id=row.id,
            quantity=row.quantity,
            avg_entry_price=row.avg_entry_price,
            entry_fee=row.entry_fee or ZERO,
            opened_at=row.opened_at,
            stop_price=row.stop_price,
            target_price=row.target_price,
            trailing_peak=max(
                (self.position.trailing_peak if self.position and self.position.id == row.id else None)
                or row.avg_entry_price,
                self.last_price or row.avg_entry_price,
            ),
        )
        self.portfolio.update_position(
            self.bot_id,
            quantity=row.quantity,
            avg_entry_price=row.avg_entry_price,
            entry_fee=row.entry_fee or ZERO,
        )

    async def _has_pending_entry(self) -> bool:
        async with self.session_factory() as session:
            order = await session.scalar(
                select(TradingOrder).where(
                    TradingOrder.bot_id == self.bot_id,
                    TradingOrder.side == OrderSide.BUY,
                    TradingOrder.status.in_(
                        (OrderStatus.SUBMITTED, OrderStatus.PARTIALLY_FILLED, OrderStatus.PENDING)
                    ),
                )
            )
        return order is not None

    async def _has_pending_exit(self) -> bool:
        async with self.session_factory() as session:
            order = await session.scalar(
                select(TradingOrder).where(
                    TradingOrder.bot_id == self.bot_id,
                    TradingOrder.side == OrderSide.SELL,
                    TradingOrder.status.in_(
                        (OrderStatus.SUBMITTED, OrderStatus.PARTIALLY_FILLED, OrderStatus.PENDING)
                    ),
                )
            )
        return order is not None

    def _client_order_id(self, bar: datetime | CandleData, action: str) -> str:
        if isinstance(bar, CandleData):
            bar_dt = bar.open_time
        else:
            bar_dt = bar
        stamp = bar_dt.astimezone(UTC).strftime("%Y%m%dT%H%M%S")
        return f"{self.bot_id}:{stamp}:{action}"[:64]

    def _bar_acted_key(self, bar_key: str, action: str) -> str:
        return f"{bar_key}:{action}"

    def _bar_acted(self, bar: CandleData, action: str) -> bool:
        return self._bar_acted_key(bar.open_time.isoformat(), action) in self._acted_bars

    def _remember_acted(self, bar: CandleData, action: str) -> None:
        key = self._bar_acted_key(bar.open_time.isoformat(), action)
        if key not in self._acted_bars:
            self._acted_bars.append(key)
        self._acted_bars = self._acted_bars[-50:]

    async def _persist_strategy_state(self) -> None:
        strategy_state: dict[str, Any] = {}
        if self.strategy_instance is not None and hasattr(self.strategy_instance, "state"):
            try:
                strategy_state = self.strategy_instance.state()
            except Exception:
                strategy_state = {}
        data = {
            "last_evaluated_bar": self._last_bar_open.isoformat() if self._last_bar_open else None,
            "acted_bars": self._acted_bars,
            "strategy": strategy_state,
        }
        async with self.session_factory() as session:
            bot = await session.get(TradingBotInstance, self.bot_id)
            if bot is not None:
                bot.strategy_state = json.dumps(data, default=str)
                await session.commit()

    def _set_pipeline_outcome(
        self,
        *,
        decision: str,
        side: str | None,
        actionable: bool,
        stage: str,
        outcome: str,
        reason: str,
        **extra: Any,
    ) -> dict[str, Any]:
        """Record where an evaluation stopped between decision and execution.

        This is diagnostic state only: it never influences sizing, risk checks
        or routing. It is kept in memory for the status API and emitted as a
        single ``SIGNAL_OUTCOME`` event once per *actionable* decision, so a
        HOLD-only bar still costs exactly one ``STRATEGY_EVALUATION`` event.
        """
        self.last_pipeline_outcome = {
            "candle": self._last_bar_open.isoformat() if self._last_bar_open else None,
            "decision": decision,
            "side": side,
            "actionable": actionable,
            "stage": stage,
            "outcome": outcome,
            "reason": reason,
            "at": datetime.now(UTC).isoformat(),
            **extra,
        }
        return self.last_pipeline_outcome

    async def _save_signal(
        self, bar: CandleData, signal: str, price: Decimal, reason: str, acted: bool
    ) -> None:
        async with self.session_factory() as session:
            session.add(
                TradingSignal(
                    id=_uid("sig"),
                    bot_id=self.bot_id,
                    symbol=self.symbol,
                    signal=signal,
                    price=price,
                    reason=reason,
                    acted=acted,
                )
            )
            await session.commit()

    async def _record_risk_event(self, reason: str, correlation_id: str | None = None) -> None:
        async with self.session_factory() as session:
            from app.models.trading import RiskEvent

            session.add(
                RiskEvent(
                    id=_uid("risk"),
                    bot_id=self.bot_id,
                    account_id=self.account_id,
                    mode=BotMode.DEMO if self.mode == "DEMO" else BotMode.LIVE,
                    code="RISK_BLOCK",
                    message=reason,
                    blocked=True,
                )
            )
            await EventLogger(session).log(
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

    async def _event(
        self,
        event_type: str,
        *,
        correlation_id: str | None = None,
        config_ref: Any = None,
        payload: Any = None,
    ) -> None:
        async with self.session_factory() as session:
            await EventLogger(session).log(
                event_type=event_type,
                bot_id=self.bot_id,
                account_id=self.account_id,
                correlation_id=correlation_id,
                market=self.symbol,
                mode=self.mode,
                strategy_name=self.strategy_name,
                strategy_version=self.strategy_version,
                config_ref=config_ref,
                payload=payload,
            )
            await session.commit()

    async def _heartbeat(self) -> None:
        async with self.session_factory() as session:
            bot = await session.get(TradingBotInstance, self.bot_id)
            if bot is not None:
                bot.last_heartbeat = datetime.now(UTC)
                if self.errors:
                    bot.last_error = self.errors[-1][:1000]
                await session.commit()

    def health(self) -> dict[str, Any]:
        now = datetime.now(UTC)
        age = (now - self._last_success).total_seconds() if self._last_success else None
        if self.status in (BotStatus.STOPPED, BotStatus.STOPPING):
            state = "STOPPED"
        elif self.status == BotStatus.ERROR:
            state = "ERROR"
        elif self.risk.state.trading_halted:
            state = "HALTED"
        elif age is None:
            state = "STARTING"
        elif age > self.risk.config.stale_data_seconds:
            state = "STALE"
        elif self._market_error_streak > 0 or not self._candles_ok:
            state = "DEGRADED"
        else:
            state = "HEALTHY"
        return {
            "state": state,
            "last_market_data_at": self._last_success.isoformat() if self._last_success else None,
            "market_data_age_seconds": round(age, 1) if age is not None else None,
            "last_price": str(self.last_price) if self.last_price is not None else None,
            "candle_fresh": self._candles_ok,
            "last_candle_close": self._last_candle_close.isoformat() if self._last_candle_close else None,
            "consecutive_market_errors": self._market_error_streak,
            "consecutive_strategy_errors": self._strategy_error_streak,
            "strategy_loaded": self.strategy_instance is not None,
            "open_position": self.position is not None,
            "halted": self.risk.state.trading_halted,
            "halt_reason": self.risk.state.halt_reason,
            "last_pipeline_outcome": self.last_pipeline_outcome,
            "trading_allowed": (
                not self.risk.state.trading_halted
                and age is not None
                and age <= self.risk.config.stale_data_seconds
                and self._candles_ok
            ),
            "simulated_execution": self.execution_config.to_dict(),
        }


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _str_or_none(value: Decimal | None) -> str | None:
    return str(value) if value is not None else None


def _allocated(portfolio: PortfolioManager, bot_id: str) -> Decimal:
    vp = portfolio.get(bot_id)
    return vp.allocated_capital if vp is not None else ZERO


async def stop_all_runners() -> None:
    for runner in list(BotRunner.all()):
        try:
            await runner.stop(graceful=False, for_shutdown=True)
        except Exception:
            continue


async def recover_running_bots(session_factory, settings) -> None:
    async with session_factory() as session:
        result = await session.execute(
            select(TradingBotInstance).where(
                TradingBotInstance.status.in_((BotStatus.RUNNING, BotStatus.STOPPING)),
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

                adapter = NobitexAdapter(
                    base_url=getattr(settings, "nobitex_base_url", "https://apiv2.nobitex.ir"),
                    token=getattr(settings, "nobitex_token", None),
                )
            except Exception:
                adapter = None
            risk_config = None
            if bot.risk_config:
                try:
                    risk_config = RiskConfig.from_dict(json.loads(bot.risk_config))
                except Exception:
                    risk_config = None
            execution_config = None
            if bot.execution_config:
                try:
                    execution_config = ExecutionSimConfig.from_dict(json.loads(bot.execution_config))
                except Exception:
                    execution_config = None
            strategy_params = None
            if bot.strategy_params:
                try:
                    strategy_params = json.loads(bot.strategy_params)
                except Exception:
                    strategy_params = None
            runner = BotRunner(
                bot_id=bot.id,
                session_factory=session_factory,
                account_id=bot.account_id,
                mode=bot.mode.value,
                symbol=bot.symbol,
                timeframe=bot.timeframe,
                strategy_name=bot.strategy_name,
                strategy_params=strategy_params,
                risk_config=risk_config,
                execution_config=execution_config,
                initial_capital=bot.initial_capital,
                adapter=adapter,
            )
            BotRunner.register(runner)
            try:
                await runner.start()
            except Exception as exc:
                await runner._event(
                    "BOT_ERROR",
                    payload={"error": f"recovery failed: {exc}", "fatal": True},
                )
