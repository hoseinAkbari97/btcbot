from __future__ import annotations

import json
import uuid
from datetime import datetime, UTC
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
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
from app.services.trading.bot_runner import BotRunner
from app.services.trading.risk import RiskConfig
from app.services.intelligence.base import get_intelligence_bus
from app.services.intelligence.news import NewsAgent
from app.services.intelligence.fundamental import FundamentalAgent
from app.services.trading.events import EventLogger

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
            # creation allowed; execution gated at runtime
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
            base_url=settings.nobitex_base_url if hasattr(settings, "nobitex_base_url") else "https://apiv2.nobitex.ir",
            token=settings.nobitex_token,
        )
        risk_config = None
        if bot.risk_config:
            try:
                risk_config = RiskConfig.from_dict(json.loads(bot.risk_config))
            except Exception:
                risk_config = None
        strategy_params = None
        if bot.strategy_params:
            try:
                strategy_params = json.loads(bot.strategy_params)
            except Exception:
                strategy_params = None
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


@router.get("/events")
async def list_events(
    bot_id: str | None = None,
    event_type: str | None = None,
    limit: int = 200,
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    from sqlalchemy import select
    stmt = select(TradingEvent)
    if bot_id:
        stmt = stmt.where(TradingEvent.bot_id == bot_id)
    if event_type:
        stmt = stmt.where(TradingEvent.event_type == event_type)
    stmt = stmt.order_by(TradingEvent.timestamp.desc()).limit(limit)
    res = await session.execute(stmt)
    events = res.scalars().all()
    out = []
    for e in events:
        out.append({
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
        })
    return out


@router.get("/events/export")
async def export_events(
    bot_id: str | None = None,
    session: AsyncSession = Depends(get_db_session),
):
    import json as _json

    async def gen():
        from sqlalchemy import select

        stmt = select(TradingEvent)
        if bot_id:
            stmt = stmt.where(TradingEvent.bot_id == bot_id)
        stmt = stmt.order_by(TradingEvent.timestamp.asc())
        res = await session.execute(stmt)
        for e in res.scalars().all():
            yield _json.dumps({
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
                "payload": _json.loads(e.payload) if e.payload else None,
            }) + "\n"

    return StreamingResponse(gen(), media_type="application/x-ndjson")


@router.post("/bots/start-all-demo")
async def start_all_demo(session: AsyncSession = Depends(get_db_session), settings: Settings = Depends(get_settings)):
    from sqlalchemy import select
    result = await session.execute(select(TradingBotInstance).where(TradingBotInstance.mode == BotMode.DEMO))
    bots = result.scalars().all()
    started = []
    for bot in bots:
        runner = BotRunner.get(bot.id)
        if runner is None:
            adapter = NobitexAdapter(base_url=settings.nobitex_base_url, token=settings.nobitex_token)
            risk_config = None
            if bot.risk_config:
                try:
                    risk_config = RiskConfig.from_dict(json.loads(bot.risk_config))
                except Exception:
                    risk_config = None
            runner = BotRunner(
                bot_id=bot.id,
                session_factory=SessionFactory,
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
        started.append(bot.id)
    return {"started": started}


@router.post("/bots/stop-all")
async def stop_all():
    for runner in list(BotRunner.all()):
        await runner.stop()
    return {"stopped": [r.bot_id for r in BotRunner.all()]}


@router.post("/bots/{bot_id}/risk")
async def update_risk(bot_id: str, payload: dict[str, Any], session: AsyncSession = Depends(get_db_session)):
    bot = await session.get(TradingBotInstance, bot_id)
    if bot is None:
        raise HTTPException(status_code=404, detail="bot not found")
    # merge
    existing = {}
    if bot.risk_config:
        try:
            existing = json.loads(bot.risk_config)
        except Exception:
            existing = {}
    existing.update(payload or {})
    bot.risk_config = json.dumps(existing)
    await session.commit()
    runner = BotRunner.get(bot_id)
    if runner is not None:
        runner.risk.config = RiskConfig.from_dict(existing)
    return {"status": "updated", "risk_config": existing}


@router.post("/intelligence/run")
async def run_intelligence(asset: str = "BTC", session: AsyncSession = Depends(get_db_session)):
    bus = get_intelligence_bus()
    news = NewsAgent()
    fund = FundamentalAgent()
    nres = await news.run(asset=asset)
    fres = await fund.run(asset=asset)
    logger = EventLogger(session)
    for r in nres + fres:
        bus.publish(r)
        await logger.log(
            event_type="NEWS_OBSERVATION" if r.agent_id == "news_agent" else "FUNDAMENTAL_OBSERVATION",
            market=asset,
            strategy_name=r.agent_id,
            strategy_version=r.agent_version,
            payload=r.to_dict(),
        )
    await session.commit()
    return {"news": [r.to_dict() for r in nres], "fundamental": [r.to_dict() for r in fres]}


@router.get("/intelligence")
async def get_intelligence(asset: str = "BTC", limit: int = 20):
    bus = get_intelligence_bus()
    results = bus.latest(asset, "crypto", limit=limit)
    return [r.to_dict() for r in results]


@router.get("/performance")
async def performance(session: AsyncSession = Depends(get_db_session)):
    from sqlalchemy import select
    # per-bot metrics
    bots_res = await session.execute(select(TradingBotInstance))
    bots = bots_res.scalars().all()
    out = []
    for bot in bots:
        orders_res = await session.execute(select(TradingOrder).where(TradingOrder.bot_id == bot.id))
        orders = orders_res.scalars().all()
        wins = 0
        losses = 0
        pnl = Decimal("0")
        fees = Decimal("0")
        gross_profit = Decimal("0")
        gross_loss = Decimal("0")
        exposure = Decimal("0")
        for o in orders:
            fees += o.fee or Decimal("0")
        pos_res = await session.execute(select(TradingPosition).where(TradingPosition.bot_id == bot.id))
        positions = pos_res.scalars().all()
        closed = [p for p in positions if p.closed_at is not None]
        for p in positions:
            pnl += p.realized_pnl or Decimal("0")
            if p.closed_at is not None:
                if (p.realized_pnl or Decimal("0")) > 0:
                    wins += 1
                    gross_profit += p.realized_pnl
                elif (p.realized_pnl or Decimal("0")) < 0:
                    losses += 1
                    gross_loss += abs(p.realized_pnl)
            else:
                exposure += (p.quantity or Decimal("0")) * (p.avg_entry_price or Decimal("0"))
        trade_count = len(closed)
        win_rate = (wins / trade_count) if trade_count else 0.0
        profit_factor = float(gross_profit / gross_loss) if gross_loss > 0 else None
        out.append({
            "bot_id": bot.id,
            "strategy_name": bot.strategy_name,
            "strategy_version": bot.strategy_version,
            "mode": bot.mode.value,
            "status": bot.status.value,
            "orders": len(orders),
            "trade_count": trade_count,
            "wins": wins,
            "losses": losses,
            "win_rate": round(win_rate, 4),
            "profit_factor": profit_factor,
            "realized_pnl": str(pnl),
            "unrealized_pnl": str(sum((p.unrealized_pnl or Decimal("0")) for p in positions if p.closed_at is None)),
            "fees": str(fees),
            "exposure": str(exposure),
            "open_positions": sum(1 for p in positions if p.closed_at is None),
            "allocated_capital": str(runner.risk.state.allocated_capital) if (runner := BotRunner.get(bot.id)) else "0",
        })
    return out


@router.get("/strategies")
async def list_trading_strategies():
    from app.services.strategy.loader import discover_strategies, trading_registry

    discover_strategies()
    return sorted(trading_registry.names())
