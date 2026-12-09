from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.trading import BotMode, TradingPosition

ZERO = Decimal("0")


@dataclass
class VirtualPortfolio:
    bot_id: str
    account_id: str
    mode: str
    max_capital: Decimal = ZERO
    initial_capital: Decimal = ZERO
    allocated_capital: Decimal = ZERO
    realized_pnl: Decimal = ZERO
    fees: Decimal = ZERO
    position_quantity: Decimal = ZERO
    avg_entry_price: Decimal = ZERO
    open_entry_fee: Decimal = ZERO
    last_price: Decimal | None = None
    positions: list[dict[str, Any]] = field(default_factory=list)

    @property
    def unrealized_pnl(self) -> Decimal:
        if self.last_price is None or self.position_quantity <= ZERO:
            return ZERO
        return (
            (self.last_price - self.avg_entry_price) * self.position_quantity
            - self.open_entry_fee
        )

    @property
    def equity(self) -> Decimal:
        return self.initial_capital + self.realized_pnl + self.unrealized_pnl

    @property
    def return_pct(self) -> Decimal:
        if self.initial_capital <= ZERO:
            return ZERO
        return (self.realized_pnl + self.unrealized_pnl) / self.initial_capital * Decimal("100")

    def snapshot(self) -> dict[str, Any]:
        return {
            "bot_id": self.bot_id,
            "account_id": self.account_id,
            "mode": self.mode,
            "initial_capital": str(self.initial_capital),
            "max_capital": str(self.max_capital),
            "allocated_capital": str(self.allocated_capital),
            "realized_pnl": str(self.realized_pnl),
            "unrealized_pnl": str(self.unrealized_pnl),
            "equity": str(self.equity),
            "fees": str(self.fees),
            "return_pct": str(self.return_pct),
            "position_quantity": str(self.position_quantity),
            "avg_entry_price": str(self.avg_entry_price),
            "last_price": str(self.last_price) if self.last_price is not None else None,
        }


class PortfolioManager:
    """Tracks per-bot virtual portfolios over one shared account.

    Real exchange balances are NOT modified here. The manager records
    attribution, enforces per-bot allocation and shared-account capacity, and
    can be restored from persisted positions after a restart.
    """

    def __init__(self, account_total_capital: Decimal = Decimal("1000")) -> None:
        self.account_total_capital = account_total_capital
        self._portfolios: dict[str, VirtualPortfolio] = {}
        self._global_allocated: Decimal = ZERO

    def register(
        self,
        bot_id: str,
        account_id: str,
        mode: str,
        max_capital: Decimal,
        *,
        initial_capital: Decimal | None = None,
    ) -> VirtualPortfolio:
        existing = self._portfolios.get(bot_id)
        if existing is not None:
            existing.max_capital = max_capital
            if initial_capital is not None:
                existing.initial_capital = initial_capital
            return existing
        vp = VirtualPortfolio(
            bot_id=bot_id,
            account_id=account_id,
            mode=mode,
            max_capital=max_capital,
            initial_capital=max_capital if initial_capital is None else initial_capital,
        )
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
        vp = self._portfolios.get(bot_id)
        if vp is None:
            return
        vp.allocated_capital += amount
        self._global_allocated += amount

    def release(self, bot_id: str, amount: Decimal) -> None:
        vp = self._portfolios.get(bot_id)
        if vp is None:
            return
        vp.allocated_capital = max(ZERO, vp.allocated_capital - amount)
        self._global_allocated = max(ZERO, self._global_allocated - amount)

    def mark_to_market(self, bot_id: str, price: Decimal) -> None:
        vp = self._portfolios.get(bot_id)
        if vp is not None:
            vp.last_price = price

    def apply_close(
        self,
        bot_id: str,
        *,
        released_notional: Decimal,
        realized_pnl: Decimal,
        exit_fee: Decimal,
        remaining_quantity: Decimal = ZERO,
        avg_entry_price: Decimal | None = None,
    ) -> None:
        vp = self._portfolios.get(bot_id)
        if vp is None:
            return
        self.release(bot_id, max(ZERO, released_notional - remaining_quantity * (avg_entry_price or ZERO)))
        vp.realized_pnl += realized_pnl
        vp.fees += exit_fee
        vp.position_quantity = remaining_quantity
        if avg_entry_price is not None:
            vp.avg_entry_price = avg_entry_price

    def restore(
        self,
        bot_id: str,
        *,
        position: TradingPosition | None,
        realized_pnl: Decimal,
        fees: Decimal,
        last_price: Decimal | None = None,
    ) -> None:
        vp = self._portfolios.get(bot_id)
        if vp is None:
            return
        vp.realized_pnl = realized_pnl
        vp.fees = fees
        vp.last_price = last_price
        if position is not None:
            vp.position_quantity = position.quantity
            vp.avg_entry_price = position.avg_entry_price
            vp.open_entry_fee = position.entry_fee
            notional = position.quantity * position.avg_entry_price
            # Remove any allocation registered in this process before adding
            # the restored position notional, so recovery is idempotent.
            self.release(bot_id, vp.allocated_capital)
            self.allocate(bot_id, notional)
        else:
            vp.position_quantity = ZERO
            vp.avg_entry_price = ZERO
            vp.open_entry_fee = ZERO

    def update_position(
        self,
        bot_id: str,
        *,
        quantity: Decimal,
        avg_entry_price: Decimal,
        entry_fee: Decimal,
    ) -> None:
        """Re-sync the virtual portfolio from the executed position."""
        vp = self._portfolios.get(bot_id)
        if vp is None:
            return
        vp.position_quantity = quantity
        vp.avg_entry_price = avg_entry_price
        # Entry fees are recognised once, when the position first gains them.
        vp.fees += max(ZERO, entry_fee - vp.open_entry_fee)
        vp.open_entry_fee = entry_fee
        if quantity <= ZERO:
            self.release(bot_id, vp.allocated_capital)
        else:
            target = quantity * avg_entry_price
            self.release(bot_id, vp.allocated_capital)
            self.allocate(bot_id, target)

    def record_realized(self, bot_id: str, net_pnl: Decimal, exit_fee: Decimal) -> None:
        vp = self._portfolios.get(bot_id)
        if vp is None:
            return
        vp.realized_pnl += net_pnl
        vp.fees += exit_fee

    def snapshot(self, bot_id: str) -> dict[str, Any] | None:
        vp = self._portfolios.get(bot_id)
        return vp.snapshot() if vp is not None else None

    async def load_positions(self, session: AsyncSession, bot_id: str, mode: str) -> list[TradingPosition]:
        stmt = select(TradingPosition).where(
            TradingPosition.bot_id == bot_id,
            TradingPosition.mode == BotMode(mode),
            TradingPosition.closed_at.is_(None),
        )
        res = await session.execute(stmt)
        return list(res.scalars().all())
