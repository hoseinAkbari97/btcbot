from __future__ import annotations

import json
import uuid
from datetime import datetime, UTC
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.trading import TradingEvent


def _uid(prefix: str = "evt") -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


class EventLogger:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def log(
        self,
        *,
        event_type: str,
        bot_id: str | None = None,
        account_id: str | None = None,
        correlation_id: str | None = None,
        market: str | None = None,
        mode: str | None = None,
        strategy_name: str | None = None,
        strategy_version: str | None = None,
        config_ref: Any = None,
        payload: Any = None,
        timestamp: datetime | None = None,
    ) -> TradingEvent:
        ev = TradingEvent(
            id=_uid("evt"),
            timestamp=timestamp or datetime.now(UTC),
            bot_id=bot_id,
            account_id=account_id,
            correlation_id=correlation_id,
            event_type=event_type,
            market=market,
            mode=None if mode is None else __import__("app.models.trading", fromlist=["BotMode"]).BotMode(mode),
            strategy_name=strategy_name,
            strategy_version=strategy_version,
            config_ref=json.dumps(config_ref, default=str) if config_ref is not None else None,
            payload=json.dumps(payload, default=str) if payload is not None else None,
        )
        self.session.add(ev)
        await self.session.flush()
        return ev
