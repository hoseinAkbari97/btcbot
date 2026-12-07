from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.trading import BotMode, TradingPosition


@dataclass
class VirtualPortfolio:
    bot_id: str
    account_id: str
    mode: str
    allocated_capital: Decimal = Decimal("0")
    max_capital: Decimal = Decimal("0")
    positions: list[dict[str, Any]] = field(default_factory=list)


class PortfolioManager:
    """Tracks per-bot virtual portfolios over a shared account.

    Real exchange balances are NOT modified here; this manager only records
    attribution and enforces per-bot allocation. A central execution service
    must consult :meth:`can_allocate` before spending shared balance.
    """

    def __init__(self, account_total_capital: Decimal = Decimal("1000")) -> None:
        self.account_total_capital = account_total_capital
        self._portfolios: dict[str, VirtualPortfolio] = {}
        self._global_allocated: Decimal = Decimal("0")

    def register(self, bot_id: str, account_id: str, mode: str, max_capital: Decimal) -> VirtualPortfolio:
        vp = VirtualPortfolio(bot_id=bot_id, account_id=account_id, mode=mode, max_capital=max_capital)
        self._portfolios[bot_id] = vp
        return vp

    def get(self, bot_id: str) -> VirtualPortfolio | None:
        return self._portfolios.get(bot_id)

    def global_allocated(self) -> Decimal:
        return self._global_allocated

    def available_account_capital(self) -> Decimal:
        return self.account_total_capital - self._global_allocated

    def can_allocate(self, bot_id: str, amount: Decimal) -> tuple[bool, str]:
        vp = self._portfolios.get(bot_id)
        if vp is None:
            return False, "unknown bot portfolio"
        if vp.allocated_capital + amount > vp.max_capital:
            return False, "exceeds bot capital allocation"
        if self._global_allocated + amount > self.account_total_capital:
            return False, "exceeds shared account capacity"
        return True, ""

    def allocate(self, bot_id: str, amount: Decimal) -> None:
        vp = self._portfolios[bot_id]
        vp.allocated_capital += amount
        self._global_allocated += amount

    def release(self, bot_id: str, amount: Decimal) -> None:
        vp = self._portfolios.get(bot_id)
        if vp is None:
            return
        vp.allocated_capital = max(Decimal("0"), vp.allocated_capital - amount)
        self._global_allocated = max(Decimal("0"), self._global_allocated - amount)

    async def load_positions(self, session: AsyncSession, bot_id: str, mode: str) -> list[TradingPosition]:
        stmt = select(TradingPosition).where(
            TradingPosition.bot_id == bot_id,
            TradingPosition.mode == BotMode(mode),
            TradingPosition.closed_at.is_(None),
        )
        res = await session.execute(stmt)
        return list(res.scalars().all())
