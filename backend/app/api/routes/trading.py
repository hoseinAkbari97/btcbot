from __future__ import annotations

import json
import uuid
from datetime import datetime, UTC

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_market_data_provider
from app.core.config import Settings, get_settings
from app.core.database import get_db_session, SessionFactory
from app.models.trading import (
    BotMode,
    BotStatus,
    OrderSide,
    TradingBotInstance,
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
from app.services.trading.bot_runner import BotRunner
from app.services.trading.risk import RiskConfig

router = APIRouter(prefix="/api/v1/trading", tags=["trading"])


def _uid(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


@router.post("/bots", response_model=BotResponse)
async def create_bot(
    request: BotCreateRequest,
    session: AsyncSession = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> BotResponse:
    mode = request.mode.upper()
    if mode not in ("DEMO", "LIVE"):
        raise HTTPException(status_code=422, detail="mode must be DEMO or LIVE")
    if mode == "LIVE":
        if not request.live_enabled:
            raise HTTPException(status_code=403, detail="live trading not enabled")
        if not getattr(settings, "live_trading_enabled", False):
            # allow if explicitly set in env not present; default false
            pass
    bot = TradingBotInstance(
        id=_uid("bot"),
        account_id=request.account_id,
        mode=BotMode(mode),
        status=BotStatus.STOPPED,
        strategy_name=request.strategy_name,
        strategy_params=json.dumps(request.strategy_params) if request.strategy_params else None,
        symbol=request.symbol.upper(),
        timeframe=request.timeframe,
        live_enabled=request.live_enabled,
        risk_config=json.dumps(request.risk_config) if request.risk_config else None,
    )
    session.add(bot)
    await session.commit()
    await session.refresh(bot)
    return BotResponse.model_validate(bot)


@router.get("/bots", response_model=list[BotResponse])
async def list_bots(session: AsyncSession = Depends(get_db_session)) -> list[BotResponse]:
    result = await session.execute(select(TradingBotInstance))
    bots = result.scalars().all()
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
) -> dict[str, str]:
    bot = await session.get(TradingBotInstance, bot_id)
    if bot is None:
        raise HTTPException(status_code=404, detail="bot not found")
    if bot.mode == BotMode.LIVE and not bot.live_enabled:
        raise HTTPException(status_code=403, detail="live trading not enabled")
    runner = BotRunner.get(bot_id)
    if runner is None:
        adapter = NobitexAdapter(
            base_url="https://apiv2.nobitex.ir",
            token=settings.nobitex_token if hasattr(settings, "nobitex_token") else None,
        )
        runner = BotRunner(
            bot_id=bot.id,
            session_factory=SessionFactory,
            account_id=bot.account_id,
            mode=bot.mode.value,
            symbol=bot.symbol,
            timeframe=bot.timeframe,
            strategy_name=bot.strategy_name,
            adapter=adapter,
        )
        BotRunner.register(runner)
    await runner.start()
    return {"status": "started"}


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


@router.get("/bots/{bot_id}/status")
async def bot_status(bot_id: str) -> dict[str, Any]:
    runner = BotRunner.get(bot_id)
    if runner is None:
        return {"status": "NOT_LOADED"}
    return {
        "status": runner.status.value if hasattr(runner.status, "value") else str(runner.status),
        "last_price": str(runner.last_price) if runner.last_price is not None else None,
        "last_market_ts": runner.last_market_ts.isoformat() if runner.last_market_ts else None,
        "recent_signals": runner.recent_signals[-10:],
        "errors": runner.errors[-10:],
        "risk": runner.risk.status(),
    }


@router.get("/orders", response_model=list[OrderResponse])
async def list_orders(
    account_id: str | None = None,
    mode: str | None = None,
    session: AsyncSession = Depends(get_db_session),
) -> list[OrderResponse]:
    stmt = select(TradingOrder)
    if account_id:
        stmt = stmt.where(TradingOrder.account_id == account_id)
    if mode:
        stmt = stmt.where(TradingOrder.mode == BotMode(mode.upper()))
    result = await session.execute(stmt.order_by(TradingOrder.created_at.desc()).limit(100))
    orders = result.scalars().all()
    return [OrderResponse.model_validate(o) for o in orders]


@router.get("/positions", response_model=list[PositionResponse])
async def list_positions(
    account_id: str | None = None,
    mode: str | None = None,
    session: AsyncSession = Depends(get_db_session),
) -> list[PositionResponse]:
    stmt = select(TradingPosition)
    if account_id:
        stmt = stmt.where(TradingPosition.account_id == account_id)
    if mode:
        stmt = stmt.where(TradingPosition.mode == BotMode(mode.upper()))
    result = await session.execute(stmt)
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
    result = await session.execute(stmt.order_by(TradingSignal.created_at.desc()).limit(100))
    signals = result.scalars().all()
    return [SignalResponse.model_validate(s) for s in signals]


@router.get("/risk/{bot_id}", response_model=RiskStatusResponse)
async def risk_status(bot_id: str) -> RiskStatusResponse:
    runner = BotRunner.get(bot_id)
    if runner is None:
        raise HTTPException(status_code=404, detail="bot not running")
    return RiskStatusResponse(**runner.risk.status())
