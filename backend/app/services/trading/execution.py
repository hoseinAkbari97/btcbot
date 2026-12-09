from __future__ import annotations

from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.models.trading import BotMode, OrderSide, TradingOrder
from app.services.exchange.nobitex import NobitexAdapter
from app.services.trading.demo_executor import DemoExecutor, ExecutionResult
from app.services.trading.events import EventLogger
from app.services.trading.simulation import (
    ExecutionAssumptions,
    ExecutionSimConfig,
    OrderBook,
    SymbolRules,
)


class ExecutionService:
    """The only place that routes DEMO/LIVE order intent.

    DEMO orders go to the persistent simulator. LIVE orders remain gated by
    ``Settings.live_trading_enabled`` and are not exercised by this project.
    """

    def __init__(
        self,
        session: AsyncSession,
        *,
        mode: str,
        account_id: str,
        adapter: Any = None,
        settings: Settings | None = None,
        execution_config: ExecutionSimConfig | None = None,
        rules: SymbolRules | None = None,
    ) -> None:
        self.session = session
        self.mode = mode.upper()
        self.account_id = account_id
        self.adapter = adapter
        self.settings = settings or get_settings()
        config = execution_config or ExecutionSimConfig()
        self.execution_config = config
        self.rules = rules or SymbolRules()
        self.assumptions = ExecutionAssumptions(config, self.rules)
        self.demo_executor = DemoExecutor(session, config=config, rules=self.rules)
        self.events = EventLogger(session)

    async def submit_market_order(
        self,
        *,
        bot_id: str | None,
        symbol: str,
        side: OrderSide,
        quantity: Decimal,
        market_price: Decimal,
        client_order_id: str,
        risk_config_snapshot: str | None = None,
        orderbook: OrderBook | None = None,
        correlation_id: str | None = None,
    ) -> ExecutionResult:
        corr = correlation_id or client_order_id
        await self._log_request(
            bot_id, symbol, side, quantity, market_price, client_order_id, corr, orderbook, "MARKET"
        )

        if self.mode == "DEMO":
            result = await self.demo_executor.submit_market_order(
                account_id=self.account_id,
                bot_id=bot_id,
                symbol=symbol,
                side=side,
                quantity=quantity,
                market_price=market_price,
                client_order_id=client_order_id,
                orderbook=orderbook,
                risk_config_snapshot=risk_config_snapshot,
            )
            await self._log_result(bot_id, symbol, corr, result, market_price, orderbook)
            return result

        return await self._live_order(
            bot_id=bot_id,
            symbol=symbol,
            side=side,
            quantity=quantity,
            market_price=market_price,
            client_order_id=client_order_id,
            risk_config_snapshot=risk_config_snapshot,
            corr=corr,
        )

    async def submit_limit_order(
        self,
        *,
        bot_id: str | None,
        symbol: str,
        side: OrderSide,
        quantity: Decimal,
        limit_price: Decimal,
        client_order_id: str,
        reference_price: Decimal | None = None,
        risk_config_snapshot: str | None = None,
        orderbook: OrderBook | None = None,
        ttl_seconds: int | None = None,
        correlation_id: str | None = None,
    ) -> ExecutionResult:
        if self.mode != "DEMO":
            raise RuntimeError("limit orders are only simulated in DEMO mode")
        corr = correlation_id or client_order_id
        await self._log_request(
            bot_id, symbol, side, quantity, reference_price or limit_price, client_order_id, corr, orderbook, "LIMIT"
        )
        result = await self.demo_executor.submit_limit_order(
            account_id=self.account_id,
            bot_id=bot_id,
            symbol=symbol,
            side=side,
            quantity=quantity,
            limit_price=limit_price,
            reference_price=reference_price,
            client_order_id=client_order_id,
            orderbook=orderbook,
            ttl_seconds=ttl_seconds,
            risk_config_snapshot=risk_config_snapshot,
        )
        await self._log_result(bot_id, symbol, corr, result, reference_price, orderbook)
        return result

    async def process_open_orders(
        self,
        *,
        bot_id: str,
        orderbook: OrderBook | None,
        correlation_id: str | None = None,
        block_entries: bool = False,
    ) -> list[ExecutionResult]:
        results = await self.demo_executor.process_open_orders(
            bot_id=bot_id, orderbook=orderbook, block_entries=block_entries
        )
        for result in results:
            await self.events.log(
                event_type="ORDER_UPDATED",
                bot_id=bot_id,
                account_id=self.account_id,
                correlation_id=correlation_id or result.order.client_order_id,
                market=result.order.symbol,
                mode=self.mode,
                payload={
                    "order_id": result.order.id,
                    "client_order_id": result.order.client_order_id,
                    "status": result.order.status.value,
                    "filled_quantity": str(result.order.filled_quantity),
                    "average_price": str(result.order.avg_fill_price) if result.order.avg_fill_price else None,
                    "remaining_quantity": str(result.order.quantity - result.order.filled_quantity),
                    "note": result.note,
                },
            )
        return results

    async def cancel_order(self, *, bot_id: str, client_order_id: str) -> TradingOrder | None:
        order = await self.demo_executor.cancel_order(bot_id=bot_id, client_order_id=client_order_id)
        if order is not None:
            await self.events.log(
                event_type="ORDER_CANCELED",
                bot_id=bot_id,
                account_id=self.account_id,
                correlation_id=client_order_id,
                market=order.symbol,
                mode=self.mode,
                payload={"order_id": order.id, "status": order.status.value},
            )
        return order

    async def _log_request(
        self,
        bot_id: str | None,
        symbol: str,
        side: OrderSide,
        quantity: Decimal,
        reference_price: Decimal | None,
        client_order_id: str,
        corr: str,
        orderbook: OrderBook | None,
        order_type: str,
    ) -> None:
        await self.events.log(
            event_type="ORDER_REQUEST",
            bot_id=bot_id,
            account_id=self.account_id,
            correlation_id=corr,
            market=symbol,
            mode=self.mode,
            payload={
                "client_order_id": client_order_id,
                "order_type": order_type,
                "side": side.value,
                "quantity": str(quantity),
                "reference_price": str(reference_price) if reference_price is not None else None,
                "orderbook": orderbook.top() if orderbook is not None else None,
                "market_data_source": "nobitex_orderbook" if orderbook is not None else "last_price_only",
                "simulation": self.assumptions.as_dict(),
            },
        )

    async def _log_result(
        self,
        bot_id: str | None,
        symbol: str,
        corr: str,
        result: ExecutionResult,
        reference_price: Decimal | None,
        orderbook: OrderBook | None,
    ) -> None:
        order = result.order
        if result.rejected:
            event_type = "ORDER_REJECTED"
        elif order.status.value == "FILLED":
            event_type = "ORDER_FILLED"
        elif order.status.value == "PARTIALLY_FILLED":
            event_type = "ORDER_PARTIALLY_FILLED"
        else:
            event_type = "ORDER_RESTING"
        await self.events.log(
            event_type=event_type,
            bot_id=bot_id,
            account_id=self.account_id,
            correlation_id=corr,
            market=symbol,
            mode=self.mode,
            payload={
                "order_id": order.id,
                "client_order_id": order.client_order_id,
                "status": order.status.value,
                "order_type": order.order_type.value,
                "filled_quantity": str(order.filled_quantity),
                "remaining_quantity": str(order.quantity - order.filled_quantity),
                "average_price": str(order.avg_fill_price) if order.avg_fill_price else None,
                "fee": str(order.fee),
                "fee_role": order.fee_role,
                "slippage_cost": str(order.slippage),
                "reference_price": str(reference_price) if reference_price is not None else None,
                "book_top": orderbook.top() if orderbook is not None else None,
                "note": result.note,
                "simulated": True,
                "simulation": self.assumptions.as_dict(),
            },
        )

    async def _live_order(
        self,
        *,
        bot_id: str | None,
        symbol: str,
        side: OrderSide,
        quantity: Decimal,
        market_price: Decimal,
        client_order_id: str,
        risk_config_snapshot: str | None,
        corr: str,
    ) -> ExecutionResult:
        if not getattr(self.settings, "live_trading_enabled", False):
            raise RuntimeError("live trading disabled")
        if self.adapter is None:
            raise RuntimeError("no exchange adapter")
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
        return ExecutionResult(order, Decimal("0"), None, Decimal("0"), None, False, "submitted to exchange")
