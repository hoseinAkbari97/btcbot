"""Persisted intelligence observations.

Observations live in ``trading_events`` alongside other structured trading
events, so the JSONL export is a single self-contained stream. The in-memory
bus is hydrated from these rows at startup; ``trading_events`` is the durable
record, not a cache.
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.trading import TradingEvent
from app.services.intelligence.base import IntelligenceBus, IntelligenceResult, get_intelligence_bus
from app.services.trading.events import EventLogger

OBSERVATION_EVENTS = ("NEWS_OBSERVATION", "FUNDAMENTAL_OBSERVATION")


def event_type_for(result: IntelligenceResult) -> str:
    return "NEWS_OBSERVATION" if result.agent_id == "news_agent" else "FUNDAMENTAL_OBSERVATION"


async def record_observation(
    session: AsyncSession,
    result: IntelligenceResult,
    *,
    bus: IntelligenceBus | None = None,
    bot_id: str | None = None,
    correlation_id: str | None = None,
) -> bool:
    """Publish once and persist every observation (including duplicates).

    The database keeps every collection attempt; the bus only exposes unique
    observations to strategies. Returns whether the bus accepted it as new.
    """
    active_bus = bus or get_intelligence_bus()
    is_new = active_bus.publish(result)
    logger = EventLogger(session)
    payload = result.to_dict()
    payload["duplicate"] = not is_new
    await logger.log(
        event_type=event_type_for(result),
        bot_id=bot_id,
        correlation_id=correlation_id,
        market=result.asset,
        strategy_name=result.agent_id,
        strategy_version=result.agent_version,
        payload=payload,
    )
    return is_new


async def load_recent_observations(
    session: AsyncSession,
    *,
    asset: str | None = None,
    limit: int = 500,
) -> list[IntelligenceResult]:
    stmt = (
        select(TradingEvent)
        .where(TradingEvent.event_type.in_(OBSERVATION_EVENTS))
        .order_by(TradingEvent.timestamp.desc())
        .limit(limit)
    )
    rows = list((await session.execute(stmt)).scalars().all())
    results: list[IntelligenceResult] = []
    for row in reversed(rows):
        if not row.payload:
            continue
        try:
            data = json.loads(row.payload)
        except (ValueError, TypeError):
            continue
        if asset is not None and str(data.get("asset", "")).upper() != asset.upper():
            continue
        parsed = IntelligenceResult.from_dict(data)
        if parsed is not None:
            results.append(parsed)
    return results


async def hydrate_bus(session: AsyncSession, *, bus: IntelligenceBus | None = None) -> int:
    active = bus or get_intelligence_bus()
    results = await load_recent_observations(session)
    return active.hydrate(results)


async def intelligence_snapshot(session: AsyncSession, *, asset: str = "BTC") -> list[dict[str, Any]]:
    """Return recent unique observations, hydrating from DB if the bus is cold."""
    bus = get_intelligence_bus()
    results = bus.latest(asset, "crypto", limit=50)
    if not results:
        await hydrate_bus(session)
        results = bus.latest(asset, "crypto", limit=50)
    return [r.to_dict() for r in results]
