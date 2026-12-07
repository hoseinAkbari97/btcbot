from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.models.trading import BotMode, OrderSide, TradingOrder
from app.services.exchange.nobitex import NobitexAdapter
from app.services.trading.demo_executor import DemoExecutor
from app.services.trading.events import EventLogger


class ExecutionService:
    def __init__(
        self,
        session: AsyncSession,
        *,
        mode: str,
        account_id: str,
        adapter: Any = None,
        settings: Settings | None = None,
        fee_rate: Decimal = Decimal("0.001"),
        slippage_bps: Decimal = Decimal("5"),
    ) -> None:
        self.session = session
        self.mode = mode.upper()
        self.account_id = account_id
        self.adapter = adapter
        self.settings = settings or get_settings()
        self.demo_executor = DemoExecutor(session, fee_rate=fee_rate, slippage_bps=slippage_bps)
        self.events = EventLogger(session)

    async def execute_market_order(
        self,
        *,
        bot_id: str | None,
        symbol: str,
        side: OrderSide,
        quantity: Decimal,
        market_price: Decimal,
        client_order_id: str,
        risk_config_snapshot: str | None = None,
    ) -> TradingOrder:
        corr = client_order_id
        await self.events.log(
            event_type="ORDER_REQUEST",
            bot_id=bot_id,
            account_id=self.account_id,
            correlation_id=corr,
            market=symbol,
            mode=self.mode,
            payload={"side": side.value, "quantity": str(quantity), "market_price": str(market_price)},
        )

        if self.mode == "DEMO":
            order = await self.demo_executor.execute_market_order(
                account_id=self.account_id,
                bot_id=bot_id,
                symbol=symbol,
                side=side,
                quantity=quantity,
                market_price=market_price,
                client_order_id=client_order_id,
            )
            if risk_config_snapshot is not None:
                order.risk_config_snapshot = risk_config_snapshot
            await self.events.log(
                event_type="EXCHANGE_RESPONSE",
                bot_id=bot_id,
                account_id=self.account_id,
                correlation_id=corr,
                market=symbol,
                mode=self.mode,
                payload={"order_id": order.id, "status": order.status.value, "fill_price": str(order.avg_fill_price)},
            )
            return order

        # LIVE path (disabled by default)
        if not getattr(self.settings, "live_trading_enabled", False):
            raise RuntimeError("live trading disabled")
        if self.adapter is None:
            raise RuntimeError("no exchange adapter")
        # Do not place real orders unless explicitly enabled; still gated above.
        src, dst = NobitexAdapter.normalize_symbol(symbol)
        side_str = "buy" if side == OrderSide.BUY else "sell"
        data = await self.adapter.place_order(
            side=side_str,
            src_currency=src,
            dst_currency=dst,
            amount=str(quantity),
            execution="market",
            client_order_id=client_order_id,
        )
        # For safety, do not simulate fills; record submitted order only.
        order = TradingOrder(
            id=f"ord_{client_order_id}",
            bot_id=bot_id,
            account_id=self.account_id,
            mode=BotMode.LIVE,
            client_order_id=client_order_id,
            symbol=symbol,
            side=side,
            order_type=__import__("app.models.trading", fromlist=["OrderType"]).OrderType.MARKET,
            quantity=quantity,
            price=market_price,
            status=__import__("app.models.trading", fromlist=["OrderStatus"]).OrderStatus.SUBMITTED,
            risk_config_snapshot=risk_config_snapshot,
        )
        self.session.add(order)
        await self.session.flush()
        await self.events.log(
            event_type="EXCHANGE_RESPONSE",
            bot_id=bot_id,
            account_id=self.account_id,
            correlation_id=corr,
            market=symbol,
            mode=self.mode,
            payload={"exchange": data},
        )
        return order
