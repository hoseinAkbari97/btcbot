from __future__ import annotations

import uuid
from datetime import datetime, UTC
from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.trading import (
    BotMode,
    OrderSide,
    OrderStatus,
    OrderType,
    TradingFill,
    TradingOrder,
    TradingPosition,
)


def _uid(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


class DemoExecutor:
    """Simulated execution for DEMO mode."""

    def __init__(
        self,
        session: AsyncSession,
        *,
        fee_rate: Decimal = Decimal("0.001"),
        slippage_bps: Decimal = Decimal("5"),
    ) -> None:
        self.session = session
        self.fee_rate = fee_rate
        self.slippage_bps = slippage_bps

    async def execute_market_order(
        self,
        *,
        account_id: str,
        bot_id: str | None,
        symbol: str,
        side: OrderSide,
        quantity: Decimal,
        market_price: Decimal,
        client_order_id: str,
    ) -> TradingOrder:
        # idempotency: if client_order_id exists, return existing
        # check by client_order_id
        from sqlalchemy import select
        stmt = select(TradingOrder).where(TradingOrder.client_order_id == client_order_id)
        res = await self.session.execute(stmt)
        existing_order = res.scalar_one_or_none()
        if existing_order is not None:
            return existing_order

        # slippage: buy pays higher, sell receives lower
        slip = market_price * self.slippage_bps / Decimal("10000")
        if side == OrderSide.BUY:
            fill_price = market_price + slip
        else:
            fill_price = market_price - slip
        notional = quantity * fill_price
        fee = notional * self.fee_rate

        order = TradingOrder(
            id=_uid("ord"),
            bot_id=bot_id,
            account_id=account_id,
            mode=BotMode.DEMO,
            client_order_id=client_order_id,
            symbol=symbol,
            side=side,
            order_type=OrderType.MARKET,
            quantity=quantity,
            price=market_price,
            filled_quantity=quantity,
            avg_fill_price=fill_price,
            fee=fee,
            slippage=slip * quantity,
            status=OrderStatus.FILLED,
            submitted_at=datetime.now(UTC),
            filled_at=datetime.now(UTC),
        )
        self.session.add(order)
        fill = TradingFill(
            id=_uid("fill"),
            order_id=order.id,
            quantity=quantity,
            price=fill_price,
            fee=fee,
            is_simulated=True,
        )
        self.session.add(fill)

        # update position, attributed to this bot instance
        await self._update_position(account_id, bot_id, symbol, side, quantity, fill_price, fee)
        await self.session.flush()
        return order

    async def _update_position(
        self,
        account_id: str,
        bot_id: str | None,
        symbol: str,
        side: OrderSide,
        quantity: Decimal,
        price: Decimal,
        fee: Decimal,
    ) -> None:
        from sqlalchemy import select
        stmt = select(TradingPosition).where(
            TradingPosition.account_id == account_id,
            TradingPosition.bot_id == bot_id,
            TradingPosition.mode == BotMode.DEMO,
            TradingPosition.symbol == symbol,
            TradingPosition.closed_at.is_(None),
        )
        res = await self.session.execute(stmt)
        pos = res.scalar_one_or_none()
        if side == OrderSide.BUY:
            if pos is None:
                pos = TradingPosition(
                    id=_uid("pos"),
                    bot_id=bot_id,
                    account_id=account_id,
                    mode=BotMode.DEMO,
                    symbol=symbol,
                    side=OrderSide.BUY,
                    quantity=quantity,
                    avg_entry_price=price,
                    realized_pnl=Decimal("0"),
                    unrealized_pnl=Decimal("0"),
                    opened_at=datetime.now(UTC),
                )
                self.session.add(pos)
            else:
                total_qty = pos.quantity + quantity
                pos.avg_entry_price = (pos.avg_entry_price * pos.quantity + price * quantity) / total_qty
                pos.quantity = total_qty
        else:
            if pos is not None:
                # closing/selling
                realized = (price - pos.avg_entry_price) * quantity - fee
                pos.realized_pnl += realized
                pos.quantity -= quantity
                if pos.quantity <= 0:
                    pos.closed_at = datetime.now(UTC)
                    pos.quantity = Decimal("0")
