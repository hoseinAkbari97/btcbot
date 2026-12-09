"""Persistent DEMO execution simulator.

Every fill is written as an order + fill row and applied to the bot's own
position row. Fees, spread, slippage, partial fills and expiry are simulation
assumptions; market prices and depth come from the Nobitex snapshot passed in
by the runner. The simulator never claims these fills match live execution.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, UTC, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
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
from app.services.trading.simulation import (
    ExecutionSimConfig,
    OrderBook,
    SymbolRules,
    fee_for,
    is_marketable,
    quantize_down,
    quantize_price,
    simulate_fill,
)

ZERO = Decimal("0")
EPS = Decimal("1e-12")


def _uid(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


@dataclass
class ExecutionResult:
    order: TradingOrder
    filled_quantity: Decimal
    average_price: Decimal | None
    fee: Decimal
    fee_role: str | None
    partial: bool
    note: str
    position: TradingPosition | None = None
    rejected: bool = False


class DemoExecutor:
    """Simulated execution for DEMO mode."""

    def __init__(
        self,
        session: AsyncSession,
        *,
        config: ExecutionSimConfig | None = None,
        rules: SymbolRules | None = None,
        fee_rate: Decimal | None = None,
        slippage_bps: Decimal | None = None,
    ) -> None:
        self.session = session
        self.config = config or ExecutionSimConfig()
        if fee_rate is not None:
            self.config.taker_fee_rate = fee_rate
            self.config.maker_fee_rate = fee_rate
        if slippage_bps is not None:
            self.config.slippage_bps = slippage_bps
        self.rules = rules or SymbolRules()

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
        orderbook: OrderBook | None = None,
        risk_config_snapshot: str | None = None,
    ) -> TradingOrder:
        """Backward-compatible wrapper returning the order row."""
        result = await self.submit_market_order(
            account_id=account_id,
            bot_id=bot_id,
            symbol=symbol,
            side=side,
            quantity=quantity,
            market_price=market_price,
            client_order_id=client_order_id,
            orderbook=orderbook,
            risk_config_snapshot=risk_config_snapshot,
        )
        return result.order

    # ---------------------------------------------------------------- orders

    async def submit_market_order(
        self,
        *,
        account_id: str,
        bot_id: str | None,
        symbol: str,
        side: OrderSide,
        quantity: Decimal,
        market_price: Decimal,
        client_order_id: str,
        orderbook: OrderBook | None = None,
        risk_config_snapshot: str | None = None,
    ) -> ExecutionResult:
        return await self._submit(
            account_id=account_id,
            bot_id=bot_id,
            symbol=symbol,
            side=side,
            quantity=quantity,
            order_type=OrderType.MARKET,
            reference_price=market_price,
            limit_price=None,
            client_order_id=client_order_id,
            orderbook=orderbook,
            expires_at=None,
            risk_config_snapshot=risk_config_snapshot,
        )

    async def submit_limit_order(
        self,
        *,
        account_id: str,
        bot_id: str | None,
        symbol: str,
        side: OrderSide,
        quantity: Decimal,
        limit_price: Decimal,
        reference_price: Decimal | None = None,
        client_order_id: str,
        orderbook: OrderBook | None = None,
        ttl_seconds: int | None = None,
        risk_config_snapshot: str | None = None,
    ) -> ExecutionResult:
        ttl = self.config.limit_order_ttl_seconds if ttl_seconds is None else ttl_seconds
        reference = reference_price
        if reference is None and orderbook is not None:
            reference = orderbook.mid
        return await self._submit(
            account_id=account_id,
            bot_id=bot_id,
            symbol=symbol,
            side=side,
            quantity=quantity,
            order_type=OrderType.LIMIT,
            reference_price=reference,
            limit_price=limit_price,
            client_order_id=client_order_id,
            orderbook=orderbook,
            expires_at=datetime.now(UTC) + timedelta(seconds=ttl),
            risk_config_snapshot=risk_config_snapshot,
        )

    async def _submit(
        self,
        *,
        account_id: str,
        bot_id: str | None,
        symbol: str,
        side: OrderSide,
        quantity: Decimal,
        order_type: OrderType,
        reference_price: Decimal | None,
        limit_price: Decimal | None,
        client_order_id: str,
        orderbook: OrderBook | None,
        expires_at: datetime | None,
        risk_config_snapshot: str | None,
    ) -> ExecutionResult:
        existing = await self._by_client_id(client_order_id)
        if existing is not None:
            return ExecutionResult(
                order=existing,
                filled_quantity=existing.filled_quantity,
                average_price=existing.avg_fill_price,
                fee=existing.fee,
                fee_role=existing.fee_role,
                partial=existing.status == OrderStatus.PARTIALLY_FILLED,
                note="idempotent replay of existing client_order_id",
            )

        now = datetime.now(UTC)
        side_value = side.value
        qty = quantize_down(quantity, self.rules.quantity_step)
        price = (
            quantize_price(limit_price, self.rules.price_step, side=side_value)
            if limit_price is not None
            else (quantize_price(reference_price, self.rules.price_step, side=side_value) if reference_price else None)
        )
        order = TradingOrder(
            id=_uid("ord"),
            bot_id=bot_id,
            account_id=account_id,
            mode=BotMode.DEMO,
            client_order_id=client_order_id,
            symbol=symbol,
            side=side,
            order_type=order_type,
            quantity=qty,
            price=price,
            filled_quantity=ZERO,
            fee=ZERO,
            slippage=ZERO,
            status=OrderStatus.PENDING,
            expires_at=expires_at,
            risk_config_snapshot=risk_config_snapshot,
            submitted_at=now,
        )
        self.session.add(order)

        # --- pre-trade constraints -------------------------------------
        if qty < self.rules.min_quantity:
            return self._reject(order, f"quantity below exchange minimum ({self.rules.min_quantity})")
        notional_ref = qty * (price or reference_price or ZERO)
        if notional_ref < self.rules.min_notional:
            return self._reject(order, f"notional below exchange minimum ({self.rules.min_notional})")

        if side == OrderSide.SELL:
            position = await self._open_position(account_id, bot_id, symbol)
            if position is None or position.quantity <= ZERO:
                return self._reject(order, "no open position to sell")
            if qty > position.quantity + EPS:
                return self._reject(order, "sell quantity exceeds open position")

        # --- resting limit ---------------------------------------------
        if order_type == OrderType.LIMIT and not is_marketable(side_value, price, orderbook):
            order.status = OrderStatus.SUBMITTED
            await self.session.flush()
            return ExecutionResult(
                order=order,
                filled_quantity=ZERO,
                average_price=None,
                fee=ZERO,
                fee_role=None,
                partial=False,
                note="resting limit order",
            )

        # --- immediate fill --------------------------------------------
        plan = simulate_fill(
            side=side_value,
            quantity=qty,
            book=orderbook,
            fallback_price=reference_price,
            config=self.config,
            limit_price=price if order_type == OrderType.LIMIT else None,
            maker=False,
        )
        fill_qty = self._cap_fraction(plan.filled_quantity, qty)
        if fill_qty <= ZERO or plan.average_price is None:
            order.status = OrderStatus.REJECTED
            order.error = plan.note or "no simulated liquidity"
            await self.session.flush()
            return ExecutionResult(order, ZERO, None, ZERO, None, False, order.error, rejected=True)

        role = "taker"
        position = await self._apply_fill(
            order,
            fill_qty,
            plan.average_price,
            role,
            reference_price,
            now,
        )
        self._settle_order(order, now, requested=qty)
        await self.session.flush()
        return ExecutionResult(
            order=order,
            filled_quantity=fill_qty,
            average_price=order.avg_fill_price,
            fee=order.fee,
            fee_role=role,
            partial=order.status == OrderStatus.PARTIALLY_FILLED,
            note=plan.note,
            position=position,
        )

    async def process_open_orders(
        self,
        *,
        bot_id: str,
        orderbook: OrderBook | None,
        now: datetime | None = None,
        block_entries: bool = False,
    ) -> list[ExecutionResult]:
        """Fill or expire resting orders for one bot using a fresh snapshot."""
        now = now or datetime.now(UTC)
        stmt = select(TradingOrder).where(
            TradingOrder.bot_id == bot_id,
            TradingOrder.status.in_((OrderStatus.SUBMITTED, OrderStatus.PARTIALLY_FILLED)),
        )
        orders = list((await self.session.execute(stmt)).scalars().all())
        results: list[ExecutionResult] = []
        for order in orders:
            remaining = order.quantity - order.filled_quantity
            if remaining <= ZERO:
                self._settle_order(order, now, requested=order.quantity)
                results.append(self._result(order, "already complete"))
                continue
            if order.expires_at is not None and now >= order.expires_at:
                order.status = OrderStatus.EXPIRED if order.filled_quantity <= ZERO else OrderStatus.CANCELED
                order.error = "expired before full fill" if order.filled_quantity > ZERO else "expired unfilled"
                results.append(self._result(order, order.error))
                continue

            side_value = order.side.value
            limit = order.price if order.order_type == OrderType.LIMIT else None
            # A halt blocks new exposure: leave entry orders resting instead of
            # filling them, while expiry and protective exits still run.
            if block_entries and order.side == OrderSide.BUY:
                continue
            if order.order_type == OrderType.LIMIT and not is_marketable(side_value, limit or ZERO, orderbook):
                continue

            if order.side == OrderSide.SELL:
                position = await self._open_position(order.account_id, order.bot_id, order.symbol)
                if position is None or position.quantity <= ZERO:
                    order.status = OrderStatus.CANCELED
                    order.error = "position closed before order filled"
                    results.append(self._result(order, order.error))
                    continue
                remaining = min(remaining, position.quantity)

            plan = simulate_fill(
                side=side_value,
                quantity=remaining,
                book=orderbook,
                fallback_price=order.avg_fill_price or order.price,
                config=self.config,
                limit_price=limit,
                maker=order.order_type == OrderType.LIMIT,
            )
            fill_qty = self._cap_fraction(plan.filled_quantity, order.quantity)
            if fill_qty <= ZERO or plan.average_price is None:
                continue
            role = "maker" if order.order_type == OrderType.LIMIT else "taker"
            await self._apply_fill(
                order,
                fill_qty,
                plan.average_price,
                role,
                order.price,
                now,
            )
            self._settle_order(order, now, requested=order.quantity)
            results.append(
                self._result(
                    order,
                    plan.note or ("partial fill" if order.status == OrderStatus.PARTIALLY_FILLED else "filled"),
                )
            )
        return results

    async def cancel_order(self, *, bot_id: str, client_order_id: str) -> TradingOrder | None:
        order = await self._by_client_id(client_order_id)
        if order is None or order.bot_id != bot_id:
            return None
        if order.status in (OrderStatus.SUBMITTED, OrderStatus.PARTIALLY_FILLED, OrderStatus.PENDING):
            order.status = OrderStatus.CANCELED
            order.error = "canceled by operator"
            await self.session.flush()
        return order

    async def pending_orders(self, bot_id: str) -> list[TradingOrder]:
        stmt = select(TradingOrder).where(
            TradingOrder.bot_id == bot_id,
            TradingOrder.status.in_((OrderStatus.SUBMITTED, OrderStatus.PARTIALLY_FILLED)),
        )
        return list((await self.session.execute(stmt)).scalars().all())

    # --------------------------------------------------------------- helpers

    def _cap_fraction(self, fill_qty: Decimal, requested: Decimal) -> Decimal:
        fraction = self.config.max_fill_fraction
        if fraction <= ZERO:
            return ZERO
        if fraction >= 1:
            return fill_qty
        capped = quantize_down(requested * fraction, self.rules.quantity_step)
        return min(fill_qty, capped)

    def _reject(self, order: TradingOrder, reason: str) -> ExecutionResult:
        order.status = OrderStatus.REJECTED
        order.error = reason
        return ExecutionResult(order, ZERO, None, ZERO, None, False, reason, rejected=True)

    @staticmethod
    def _result(order: TradingOrder, note: str) -> ExecutionResult:
        return ExecutionResult(
            order=order,
            filled_quantity=order.filled_quantity,
            average_price=order.avg_fill_price,
            fee=order.fee,
            fee_role=order.fee_role,
            partial=order.status == OrderStatus.PARTIALLY_FILLED,
            note=note,
        )

    async def _by_client_id(self, client_order_id: str) -> TradingOrder | None:
        stmt = select(TradingOrder).where(TradingOrder.client_order_id == client_order_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def _open_position(
        self, account_id: str, bot_id: str | None, symbol: str
    ) -> TradingPosition | None:
        stmt = select(TradingPosition).where(
            TradingPosition.account_id == account_id,
            TradingPosition.bot_id == bot_id,
            TradingPosition.mode == BotMode.DEMO,
            TradingPosition.symbol == symbol,
            TradingPosition.closed_at.is_(None),
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    def _settle_order(self, order: TradingOrder, now: datetime, *, requested: Decimal) -> None:
        if order.filled_quantity >= requested - EPS:
            order.status = OrderStatus.FILLED
            order.filled_at = now
            if order.error and "partial" in order.error:
                order.error = None
        elif order.filled_quantity > ZERO:
            order.status = OrderStatus.PARTIALLY_FILLED
        else:
            order.status = OrderStatus.SUBMITTED

    async def _apply_fill(
        self,
        order: TradingOrder,
        fill_qty: Decimal,
        price: Decimal,
        role: str,
        reference_price: Decimal | None,
        now: datetime,
    ) -> TradingPosition | None:
        notional = fill_qty * price
        fee = fee_for(notional, self.config, role)

        previous_cost = (order.avg_fill_price or ZERO) * order.filled_quantity
        order.filled_quantity += fill_qty
        order.fee += fee
        order.fee_role = role
        order.avg_fill_price = (previous_cost + notional) / order.filled_quantity
        if reference_price is not None:
            order.slippage += abs(price - reference_price) * fill_qty

        self.session.add(
            TradingFill(
                id=_uid("fill"),
                order_id=order.id,
                quantity=fill_qty,
                price=price,
                fee=fee,
                is_simulated=True,
            )
        )

        position = await self._open_position(order.account_id, order.bot_id, order.symbol)
        if order.side == OrderSide.BUY:
            if position is None:
                position = TradingPosition(
                    id=_uid("pos"),
                    bot_id=order.bot_id,
                    account_id=order.account_id,
                    mode=BotMode.DEMO,
                    symbol=order.symbol,
                    side=OrderSide.BUY,
                    quantity=fill_qty,
                    avg_entry_price=price,
                    realized_pnl=ZERO,
                    unrealized_pnl=ZERO,
                    entry_fee=fee,
                    exit_fee=ZERO,
                    opened_at=now,
                )
                self.session.add(position)
            else:
                total = position.quantity + fill_qty
                position.avg_entry_price = (
                    position.avg_entry_price * position.quantity + price * fill_qty
                ) / total
                position.quantity = total
                position.entry_fee += fee
            await self.session.flush()
            return position

        if position is None:
            return None
        qty = min(fill_qty, position.quantity)
        if qty <= ZERO:
            return position
        gross = (price - position.avg_entry_price) * qty
        full_close = qty >= position.quantity - EPS
        entry_fee_portion = position.entry_fee if full_close else position.entry_fee * (qty / position.quantity)
        net = gross - entry_fee_portion - fee
        position.realized_pnl += net
        position.exit_fee += fee
        # Accumulate the whole trade's gross result; a close can span several
        # partial exits, and each tranche contributes its own gross PnL.
        position.gross_pnl = (position.gross_pnl or ZERO) + gross
        # Keep the entry fee on a fully closed trade so the completed-trade
        # record retains the total cost; only a partial close consumes a share.
        if not full_close:
            position.entry_fee -= entry_fee_portion
        position.quantity -= qty
        position.exit_price = price
        if position.quantity <= self.rules.quantity_step / Decimal("2"):
            position.quantity = ZERO
            position.closed_at = now
            position.net_pnl = position.realized_pnl
            position.holding_seconds = int((now - _aware(position.opened_at)).total_seconds())
            if position.exit_reason is None:
                position.exit_reason = "strategy_exit"
        await self.session.flush()
        return position


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)
