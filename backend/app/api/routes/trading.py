from __future__ import annotations

import json
import uuid
from datetime import datetime, UTC, timedelta
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import get_db_session, SessionFactory
from app.models.trading import (
    BotMode,
    BotStatus,
    OrderStatus,
    TradingBotInstance,
    TradingEvent,
    TradingOrder,
    TradingPosition,
    TradingSignal,
)
from app.schemas.trading import (
    BotCreateRequest,
    BotResponse,
    OrderResponse,
    PositionResponse,
    RiskStatusResponse,
    SignalResponse,
)
from app.services.exchange.nobitex import NobitexAdapter
from app.services.intelligence.base import get_intelligence_bus
from app.services.intelligence.fundamental import FundamentalAgent
from app.services.intelligence.news import NewsAgent
from app.services.intelligence.store import (
    hydrate_bus,
    intelligence_snapshot,
    record_observation,
)
from app.services.trading.benchmark import fetch_benchmark
from app.services.trading.bot_runner import BotRunner
from app.services.trading.execution import ExecutionService
from app.services.trading.risk import RiskConfig
from app.services.trading.simulation import ExecutionSimConfig

router = APIRouter(prefix="/api/v1/trading", tags=["trading"])

DEFAULT_ACCOUNT = "default"


def _uid(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def _parse_enum(enum_cls: Any, value: str, field: str) -> Any:
    """Parse a query/filter value, turning an unknown member into a 422."""
    try:
        return enum_cls(value.upper())
    except ValueError as exc:
        allowed = ", ".join(member.value for member in enum_cls)
        raise HTTPException(
            status_code=422, detail=f"unknown {field} {value!r} (allowed: {allowed})"
        ) from exc


def _adapter(settings: Settings) -> NobitexAdapter:
    return NobitexAdapter(
        base_url=getattr(settings, "nobitex_base_url", "https://apiv2.nobitex.ir"),
        token=getattr(settings, "nobitex_token", None),
    )


async def _start_bot(bot: TradingBotInstance, settings: Settings) -> BotRunner:
    if bot.mode == BotMode.LIVE and not getattr(settings, "live_trading_enabled", False):
        raise RuntimeError("live trading is globally disabled")
    runner = BotRunner.get(bot.id)
    if runner is None:
        risk_config = None
        if bot.risk_config:
            try:
                risk_config = RiskConfig.from_dict(json.loads(bot.risk_config))
            except (ValueError, TypeError):
                risk_config = None
        strategy_params = None
        if bot.strategy_params:
            try:
                strategy_params = json.loads(bot.strategy_params)
            except (ValueError, TypeError):
                strategy_params = None
        execution_config = None
        if bot.execution_config:
            try:
                execution_config = ExecutionSimConfig.from_dict(json.loads(bot.execution_config))
            except (ValueError, TypeError):
                execution_config = None
        runner = BotRunner(
            bot_id=bot.id,
            session_factory=SessionFactory,
            account_id=bot.account_id,
            mode=bot.mode.value,
            symbol=bot.symbol,
            timeframe=bot.timeframe,
            strategy_name=bot.strategy_name,
            strategy_params=strategy_params,
            risk_config=risk_config,
            execution_config=execution_config,
            initial_capital=bot.initial_capital,
            adapter=_adapter(settings),
        )
        BotRunner.register(runner)
    await runner.start()
    return runner


@router.post("/bots", response_model=BotResponse)
async def create_bot(
    request: BotCreateRequest,
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> BotResponse:
    mode = request.mode.upper()
    if mode not in ("DEMO", "LIVE"):
        raise HTTPException(status_code=422, detail="mode must be DEMO or LIVE")
    if mode == "LIVE" and not request.live_enabled:
        raise HTTPException(status_code=403, detail="live trading not enabled")
    if request.initial_capital <= 0:
        raise HTTPException(status_code=422, detail="initial_capital must be positive")
    if request.bot_id:
        existing = await session.get(TradingBotInstance, request.bot_id)
        if existing is not None:
            if existing.mode != BotMode(mode):
                raise HTTPException(
                    status_code=409,
                    detail=(
                        f"bot {request.bot_id!r} already exists in {existing.mode.value} mode; "
                        "refusing to reuse it for a " + mode + " bot"
                    ),
                )
            return BotResponse.model_validate(existing)
    strategy_name = request.strategy_name
    from app.services.strategy.loader import discover_strategies, trading_registry
    from app.services.trading.bot_runner import STRATEGY_ALIASES

    discover_strategies()
    if strategy_name not in trading_registry and strategy_name not in STRATEGY_ALIASES:
        raise HTTPException(status_code=422, detail=f"unknown strategy {strategy_name!r}")
    bot = TradingBotInstance(
        id=request.bot_id or _uid("bot"),
        account_id=request.account_id,
        mode=BotMode(mode),
        status=BotStatus.STOPPED,
        strategy_name=strategy_name,
        strategy_params=json.dumps(request.strategy_params) if request.strategy_params else None,
        symbol=request.symbol.upper(),
        timeframe=request.timeframe,
        live_enabled=request.live_enabled,
        risk_config=json.dumps(request.risk_config) if request.risk_config else None,
        execution_config=json.dumps(request.execution_config) if request.execution_config else None,
        initial_capital=request.initial_capital,
    )
    session.add(bot)
    await session.commit()
    await session.refresh(bot)
    return BotResponse.model_validate(bot)


@router.get("/bots", response_model=list[BotResponse])
async def list_bots(
    symbol: str | None = None,
    timeframe: str | None = None,
    strategy_name: str | None = None,
    status: str | None = None,
    account_id: str | None = None,
    limit: int = 200,
    session: AsyncSession = Depends(get_db_session),
) -> list[BotResponse]:
    stmt = select(TradingBotInstance)
    if symbol:
        stmt = stmt.where(TradingBotInstance.symbol == symbol.upper())
    if timeframe:
        stmt = stmt.where(TradingBotInstance.timeframe == timeframe)
    if strategy_name:
        stmt = stmt.where(TradingBotInstance.strategy_name == strategy_name)
    if status:
        stmt = stmt.where(TradingBotInstance.status == _parse_enum(BotStatus, status, "status"))
    if account_id:
        stmt = stmt.where(TradingBotInstance.account_id == account_id)
    stmt = stmt.order_by(TradingBotInstance.created_at.desc()).limit(min(max(limit, 1), 500))
    bots = (await session.execute(stmt)).scalars().all()
    return [BotResponse.model_validate(b) for b in bots]


@router.get("/bots/{bot_id}", response_model=BotResponse)
async def get_bot(bot_id: str, session: AsyncSession = Depends(get_db_session)) -> BotResponse:
    bot = await session.get(TradingBotInstance, bot_id)
    if bot is None:
        raise HTTPException(status_code=404, detail="bot not found")
    return BotResponse.model_validate(bot)


@router.post("/bots/{bot_id}/start")
async def start_bot(
    bot_id: str,
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    bot = await session.get(TradingBotInstance, bot_id)
    if bot is None:
        raise HTTPException(status_code=404, detail="bot not found")
    if bot.mode == BotMode.LIVE and not getattr(settings, "live_trading_enabled", False):
        raise HTTPException(status_code=403, detail="live trading is globally disabled")
    if bot.mode == BotMode.LIVE and not bot.live_enabled:
        raise HTTPException(status_code=403, detail="live trading not enabled")
    try:
        await _start_bot(bot, settings)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"status": "started", "bot_id": bot_id}


@router.post("/bots/{bot_id}/stop")
async def stop_bot(bot_id: str) -> dict[str, str]:
    runner = BotRunner.get(bot_id)
    if runner is None:
        raise HTTPException(status_code=404, detail="bot not running")
    await runner.stop()
    return {"status": "stopped"}


@router.post("/bots/{bot_id}/emergency-stop")
async def emergency_stop(bot_id: str) -> dict[str, str]:
    runner = BotRunner.get(bot_id)
    if runner is None:
        raise HTTPException(status_code=404, detail="bot not running")
    await runner.emergency_stop()
    return {"status": "emergency_stopped"}


@router.post("/bots/{bot_id}/resume")
async def resume_bot(bot_id: str) -> dict[str, str]:
    runner = BotRunner.get(bot_id)
    if runner is None:
        raise HTTPException(status_code=404, detail="bot not running")
    runner.risk.resume()
    await runner._event("BOT_RESUMED", payload={"reason": "manual resume"})
    return {"status": "resumed"}


@router.get("/bots/{bot_id}/status")
async def bot_status(bot_id: str, session: AsyncSession = Depends(get_db_session)) -> dict[str, Any]:
    runner = BotRunner.get(bot_id)
    if runner is None:
        return {"status": "NOT_LOADED"}
    pending = list(
        (
            await session.execute(
                select(TradingOrder).where(
                    TradingOrder.bot_id == bot_id,
                    TradingOrder.status.in_((OrderStatus.SUBMITTED, OrderStatus.PARTIALLY_FILLED)),
                )
            )
        )
        .scalars()
        .all()
    )
    return {
        "status": runner.status.value if hasattr(runner.status, "value") else str(runner.status),
        "health": runner.health(),
        "last_price": str(runner.last_price) if runner.last_price is not None else None,
        "last_market_ts": runner.last_market_ts.isoformat() if runner.last_market_ts else None,
        "last_decision_reason": runner.last_decision_reason,
        "last_pipeline_outcome": runner.last_pipeline_outcome,
        "strategy": {
            "requested_name": runner.strategy_name,
            "implementation": runner.strategy_impl_name,
            "version": runner.strategy_version,
            "fingerprint": runner.strategy_fingerprint,
            "params": runner.strategy_params,
        },
        "portfolio": runner.portfolio.snapshot(bot_id),
        "position": runner._position_payload(),
        "pending_orders": [
            {
                "order_id": o.id,
                "client_order_id": o.client_order_id,
                "side": o.side.value,
                "quantity": str(o.quantity),
                "filled_quantity": str(o.filled_quantity),
                "price": str(o.price) if o.price is not None else None,
                "expires_at": o.expires_at.isoformat() if o.expires_at else None,
            }
            for o in pending
        ],
        "recent_signals": runner.recent_signals[-10:],
        "errors": runner.errors[-10:],
        "risk": runner.risk.status(),
    }


@router.get("/bots/{bot_id}/health")
async def bot_health(bot_id: str) -> dict[str, Any]:
    runner = BotRunner.get(bot_id)
    if runner is None:
        raise HTTPException(status_code=404, detail="bot not loaded")
    return {"bot_id": bot_id, **runner.health()}


@router.get("/bots/{bot_id}/orders")
async def bot_orders(
    bot_id: str,
    status: str | None = None,
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    stmt = select(TradingOrder).where(TradingOrder.bot_id == bot_id)
    if status:
        stmt = stmt.where(TradingOrder.status == _parse_enum(OrderStatus, status, "status"))
    stmt = stmt.order_by(TradingOrder.created_at.desc()).limit(200)
    orders = (await session.execute(stmt)).scalars().all()
    return [
        {
            "id": o.id,
            "client_order_id": o.client_order_id,
            "side": o.side.value,
            "order_type": o.order_type.value,
            "quantity": str(o.quantity),
            "filled_quantity": str(o.filled_quantity),
            "price": str(o.price) if o.price is not None else None,
            "avg_fill_price": str(o.avg_fill_price) if o.avg_fill_price is not None else None,
            "fee": str(o.fee),
            "fee_role": o.fee_role,
            "slippage": str(o.slippage),
            "status": o.status.value,
            "expires_at": o.expires_at.isoformat() if o.expires_at else None,
            "error": o.error,
        }
        for o in orders
    ]


@router.post("/bots/{bot_id}/orders/{client_order_id}/cancel")
async def cancel_order(
    bot_id: str,
    client_order_id: str,
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    bot = await _bot_or_404(bot_id)
    async with SessionFactory() as session:
        execution = ExecutionService(
            session,
            mode=bot.mode.value,
            account_id=bot.account_id,
            adapter=_adapter(settings),
        )
        order = await execution.cancel_order(bot_id=bot_id, client_order_id=client_order_id)
        await session.commit()
    if order is None:
        raise HTTPException(status_code=404, detail="order not found")
    return {"status": order.status.value, "order_id": order.id}


@router.get("/orders", response_model=list[OrderResponse])
async def list_orders(
    account_id: str | None = None,
    mode: str | None = None,
    bot_id: str | None = None,
    status: str | None = None,
    limit: int = 200,
    session: AsyncSession = Depends(get_db_session),
) -> list[OrderResponse]:
    stmt = select(TradingOrder)
    if account_id:
        stmt = stmt.where(TradingOrder.account_id == account_id)
    if mode:
        stmt = stmt.where(TradingOrder.mode == _parse_enum(BotMode, mode, "mode"))
    if bot_id:
        stmt = stmt.where(TradingOrder.bot_id == bot_id)
    if status:
        stmt = stmt.where(TradingOrder.status == _parse_enum(OrderStatus, status, "status"))
    result = await session.execute(
        stmt.order_by(TradingOrder.created_at.desc()).limit(min(max(limit, 1), 500))
    )
    orders = result.scalars().all()
    return [OrderResponse.model_validate(o) for o in orders]


@router.get("/positions", response_model=list[PositionResponse])
async def list_positions(
    account_id: str | None = None,
    mode: str | None = None,
    bot_id: str | None = None,
    open_only: bool = False,
    session: AsyncSession = Depends(get_db_session),
) -> list[PositionResponse]:
    stmt = select(TradingPosition)
    if account_id:
        stmt = stmt.where(TradingPosition.account_id == account_id)
    if mode:
        stmt = stmt.where(TradingPosition.mode == _parse_enum(BotMode, mode, "mode"))
    if bot_id:
        stmt = stmt.where(TradingPosition.bot_id == bot_id)
    if open_only:
        stmt = stmt.where(TradingPosition.closed_at.is_(None))
    result = await session.execute(stmt.order_by(TradingPosition.opened_at.desc()).limit(500))
    positions = result.scalars().all()
    return [PositionResponse.model_validate(p) for p in positions]


@router.get("/signals", response_model=list[SignalResponse])
async def list_signals(
    bot_id: str | None = None,
    session: AsyncSession = Depends(get_db_session),
) -> list[SignalResponse]:
    stmt = select(TradingSignal)
    if bot_id:
        stmt = stmt.where(TradingSignal.bot_id == bot_id)
    result = await session.execute(stmt.order_by(TradingSignal.created_at.desc()).limit(200))
    signals = result.scalars().all()
    return [SignalResponse.model_validate(s) for s in signals]


@router.get("/risk/{bot_id}", response_model=RiskStatusResponse)
async def risk_status(bot_id: str) -> RiskStatusResponse:
    runner = BotRunner.get(bot_id)
    if runner is None:
        raise HTTPException(status_code=404, detail="bot not running")
    return RiskStatusResponse(**runner.risk.status())


@router.get("/events")
async def list_events(
    bot_id: str | None = None,
    event_type: str | None = None,
    symbol: str | None = None,
    limit: int = 200,
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    stmt = select(TradingEvent)
    if bot_id:
        stmt = stmt.where(TradingEvent.bot_id == bot_id)
    if event_type:
        stmt = stmt.where(TradingEvent.event_type == event_type)
    if symbol:
        stmt = stmt.where(TradingEvent.market == symbol.upper())
    stmt = stmt.order_by(TradingEvent.timestamp.desc()).limit(min(max(limit, 1), 1000))
    res = await session.execute(stmt)
    events = res.scalars().all()
    return [
        {
            "id": e.id,
            "timestamp": e.timestamp.isoformat() if e.timestamp else None,
            "bot_id": e.bot_id,
            "account_id": e.account_id,
            "correlation_id": e.correlation_id,
            "event_type": e.event_type,
            "market": e.market,
            "mode": e.mode.value if e.mode else None,
            "strategy_name": e.strategy_name,
            "strategy_version": e.strategy_version,
            "config_ref": e.config_ref,
            "payload": e.payload,
        }
        for e in events
    ]


@router.get("/events/export")
async def export_events(
    bot_id: str | None = None,
    event_type: str | None = None,
    symbol: str | None = None,
):
    async def gen():
        stmt = select(TradingEvent)
        if bot_id:
            stmt = stmt.where(TradingEvent.bot_id == bot_id)
        if event_type:
            stmt = stmt.where(TradingEvent.event_type == event_type)
        if symbol:
            # Intelligence observations are stored under the base asset
            # (``BTC``) while trading events use the symbol (``BTCUSDT``).
            # Keep both so the JSONL export stays a self-contained stream.
            code = symbol.upper()
            base = code.removesuffix("USDT").removesuffix("USD")
            stmt = stmt.where(or_(TradingEvent.market == code, TradingEvent.market == base))
        stmt = stmt.order_by(TradingEvent.timestamp.asc())
        # Own the session for the lifetime of the streamed response: FastAPI
        # tears down ``Depends`` sessions before the body is consumed.
        async with SessionFactory() as session:
            result = await session.stream(stmt)
            async for e in result.scalars():
                yield json.dumps(
                    {
                        "id": e.id,
                        "timestamp": e.timestamp.isoformat() if e.timestamp else None,
                        "bot_id": e.bot_id,
                        "account_id": e.account_id,
                        "correlation_id": e.correlation_id,
                        "event_type": e.event_type,
                        "market": e.market,
                        "mode": e.mode.value if e.mode else None,
                        "strategy_name": e.strategy_name,
                        "strategy_version": e.strategy_version,
                        "config_ref": json.loads(e.config_ref) if e.config_ref else None,
                        "payload": json.loads(e.payload) if e.payload else None,
                    }
                ) + "\n"

    return StreamingResponse(
        gen(),
        media_type="application/x-ndjson",
        headers={"Content-Disposition": 'attachment; filename="trading-events.jsonl"'},
    )


@router.post("/bots/start-all-demo")
async def start_all_demo(
    symbol: str | None = None,
    timeframe: str | None = None,
    account_id: str | None = None,
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    stmt = select(TradingBotInstance).where(TradingBotInstance.mode == BotMode.DEMO)
    if symbol:
        stmt = stmt.where(TradingBotInstance.symbol == symbol.upper())
    if timeframe:
        stmt = stmt.where(TradingBotInstance.timeframe == timeframe)
    if account_id:
        stmt = stmt.where(TradingBotInstance.account_id == account_id)
    bots = (await session.execute(stmt)).scalars().all()
    started: list[str] = []
    errors: list[dict[str, str]] = []
    for bot in bots:
        try:
            await _start_bot(bot, settings)
            started.append(bot.id)
        except Exception as exc:
            errors.append({"bot_id": bot.id, "error": str(exc)})
    return {"started": started, "errors": errors, "count": len(started)}


@router.post("/bots/stop-all")
async def stop_all(
    symbol: str | None = None,
    timeframe: str | None = None,
    account_id: str | None = None,
) -> dict[str, list[str]]:
    stopped: list[str] = []
    for runner in list(BotRunner.all()):
        if symbol and runner.symbol != symbol.upper():
            continue
        if timeframe and runner.timeframe != timeframe:
            continue
        if account_id and runner.account_id != account_id:
            continue
        await runner.stop()
        stopped.append(runner.bot_id)
    return {"stopped": stopped}


@router.post("/bots/{bot_id}/risk")
async def update_risk(
    bot_id: str,
    payload: dict[str, Any],
    approve: bool = False,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    bot = await session.get(TradingBotInstance, bot_id)
    if bot is None:
        raise HTTPException(status_code=404, detail="bot not found")
    existing: dict[str, Any] = {}
    if bot.risk_config:
        try:
            existing = json.loads(bot.risk_config)
        except ValueError:
            existing = {}
    proposed = {**existing, **(payload or {})}
    # Risk changes are never applied silently. Without an explicit
    # ``approve=true`` the request only reports the proposed configuration so a
    # human can review it; the running bot keeps its current limits.
    if not approve:
        return {
            "status": "approval_required",
            "requires_explicit_approval": True,
            "risk_config": existing,
            "proposed_risk_config": proposed,
        }
    bot.risk_config = json.dumps(proposed)
    await session.commit()
    runner = BotRunner.get(bot_id)
    if runner is not None:
        runner.risk.config = RiskConfig.from_dict(proposed)
    return {
        "status": "updated",
        "requires_explicit_approval": False,
        "risk_config": proposed,
    }


@router.post("/intelligence/run")
async def run_intelligence(asset: str = "BTC", session: AsyncSession = Depends(get_db_session)):
    bus = get_intelligence_bus()
    news = NewsAgent()
    fund = FundamentalAgent()
    nres = await news.run(asset=asset)
    fres = await fund.run(asset=asset)
    accepted = 0
    duplicates = 0
    for result in nres + fres:
        is_new = await record_observation(session, result, bus=bus)
        accepted += int(is_new)
        duplicates += int(not is_new)
    await session.commit()
    return {
        "news": [r.to_dict() for r in nres],
        "fundamental": [r.to_dict() for r in fres],
        "accepted": accepted,
        "duplicates": duplicates,
        "advisory_only": True,
    }


@router.get("/intelligence")
async def get_intelligence(
    asset: str = "BTC",
    limit: int = 20,
    session: AsyncSession = Depends(get_db_session),
):
    rows = await intelligence_snapshot(session, asset=asset)
    return rows[-min(max(limit, 1), 100):]


@router.get("/benchmark")
async def benchmark(
    symbol: str = "BTCUSDT",
    timeframe: str = "1h",
    capital: Decimal | None = None,
    start: str | None = None,
    end: str | None = None,
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    account = await _default_account(session)
    bot = await session.scalar(
        select(TradingBotInstance)
        .where(
            TradingBotInstance.mode == BotMode.DEMO,
            TradingBotInstance.symbol == symbol.upper(),
            TradingBotInstance.timeframe == timeframe,
        )
        .order_by(TradingBotInstance.created_at.asc())
        .limit(1)
    )
    if capital is None:
        capital = bot.initial_capital if bot is not None else Decimal("1000")
    start_dt = _parse_dt(start) if start else (
        _aware(bot.started_at) if bot is not None and bot.started_at else datetime.now(UTC) - timedelta(days=7)
    )
    end_dt = _parse_dt(end) if end else datetime.now(UTC)
    result = await fetch_benchmark(
        _adapter(settings),
        symbol=symbol.upper(),
        timeframe=timeframe,
        start=start_dt,
        end=end_dt,
        capital=capital,
    )
    result.update({"account": account, "start_requested": start_dt.isoformat(), "end_requested": end_dt.isoformat()})
    return result


@router.get("/performance")
async def performance(
    symbol: str | None = None,
    timeframe: str | None = None,
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    stmt = select(TradingBotInstance)
    if symbol:
        stmt = stmt.where(TradingBotInstance.symbol == symbol.upper())
    if timeframe:
        stmt = stmt.where(TradingBotInstance.timeframe == timeframe)
    bots = (await session.execute(stmt)).scalars().all()
    out: list[dict[str, Any]] = []
    for bot in bots:
        orders = list(
            (await session.execute(select(TradingOrder).where(TradingOrder.bot_id == bot.id)))
            .scalars()
            .all()
        )
        positions = list(
            (await session.execute(select(TradingPosition).where(TradingPosition.bot_id == bot.id)))
            .scalars()
            .all()
        )
        closed = [p for p in positions if p.closed_at is not None]
        # A partially reduced position still holds realized P&L from the exits
        # that already happened, so closed trades alone are not the whole story.
        realized = sum(
            (p.net_pnl if p.net_pnl is not None else p.realized_pnl) or Decimal("0") for p in closed
        ) + sum((p.realized_pnl or Decimal("0")) for p in positions if p.closed_at is None)
        gross = sum((p.gross_pnl or Decimal("0")) for p in closed)
        fees = sum(((p.entry_fee or Decimal("0")) + (p.exit_fee or Decimal("0"))) for p in positions)
        wins = sum(1 for p in closed if (p.net_pnl or Decimal("0")) > 0)
        losses = sum(1 for p in closed if (p.net_pnl or Decimal("0")) < 0)
        gross_profit = sum((p.net_pnl or Decimal("0")) for p in closed if (p.net_pnl or Decimal("0")) > 0)
        gross_loss = abs(sum((p.net_pnl or Decimal("0")) for p in closed if (p.net_pnl or Decimal("0")) < 0))
        exposure = sum(
            (p.quantity or Decimal("0")) * (p.avg_entry_price or Decimal("0"))
            for p in positions
            if p.closed_at is None
        )
        runner = BotRunner.get(bot.id)
        snapshot = runner.portfolio.snapshot(bot.id) if runner is not None else None
        unrealized = (
            Decimal(snapshot["unrealized_pnl"])
            if snapshot is not None
            else sum(
                (p.unrealized_pnl or Decimal("0")) for p in positions if p.closed_at is None
            )
        )
        initial = bot.initial_capital or Decimal("1000")
        equity = initial + realized + unrealized
        trade_count = len(closed)
        out.append(
            {
                "bot_id": bot.id,
                "account_id": bot.account_id,
                "strategy_name": bot.strategy_name,
                "strategy_version": bot.strategy_version,
                "symbol": bot.symbol,
                "timeframe": bot.timeframe,
                "mode": bot.mode.value,
                "status": bot.status.value,
                "health": runner.health()["state"] if runner is not None else None,
                "initial_capital": str(initial),
                "orders": len(orders),
                "trade_count": trade_count,
                "wins": wins,
                "losses": losses,
                "win_rate": round(wins / trade_count, 4) if trade_count else 0.0,
                "profit_factor": float(gross_profit / gross_loss) if gross_loss > 0 else None,
                "gross_pnl": str(gross),
                "realized_pnl": str(realized),
                "unrealized_pnl": str(unrealized),
                "fees": str(fees),
                "net_pnl": str(realized + unrealized),
                "return_pct": str(round((realized + unrealized) / initial * Decimal("100"), 4)) if initial > 0 else "0",
                "equity": str(equity),
                "exposure": str(exposure),
                "open_positions": sum(1 for p in positions if p.closed_at is None),
                "allocated_capital": str(
                    Decimal(snapshot["allocated_capital"])
                    if snapshot is not None
                    else exposure
                ),
                "started_at": bot.started_at.isoformat() if bot.started_at else None,
            }
        )
    return out


@router.get("/strategies")
async def list_trading_strategies():
    from app.services.strategy.loader import discover_strategies, trading_registry

    discover_strategies()
    return sorted(trading_registry.names())


async def _bot_or_404(bot_id: str) -> TradingBotInstance:
    async with SessionFactory() as session:
        bot = await session.get(TradingBotInstance, bot_id)
    if bot is None:
        raise HTTPException(status_code=404, detail="bot not found")
    return bot


async def _default_account(session: AsyncSession) -> str:
    account = await session.scalar(select(TradingBotInstance.account_id).limit(1))
    return account or DEFAULT_ACCOUNT


def _parse_dt(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"invalid datetime {value!r}") from exc
    return _aware(parsed)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)
