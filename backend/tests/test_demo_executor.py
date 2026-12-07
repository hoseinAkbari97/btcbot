import pytest
from decimal import Decimal
from datetime import UTC, datetime

from app.models.trading import OrderSide
from app.services.trading.demo_executor import DemoExecutor


@pytest.mark.asyncio
async def test_demo_executor_creates_order_and_fill(db_session):
    ex = DemoExecutor(db_session, fee_rate=Decimal("0.001"), slippage_bps=Decimal("5"))
    order = await ex.execute_market_order(
        account_id="acc1",
        bot_id=None,
        symbol="BTCUSDT",
        side=OrderSide.BUY,
        quantity=Decimal("0.001"),
        market_price=Decimal("50000"),
        client_order_id="c1",
    )
    await db_session.commit()
    assert order.status.value == "FILLED"
    assert order.filled_quantity == Decimal("0.001")
    assert order.fee > 0
    assert order.slippage >= 0
    # idempotency
    order2 = await ex.execute_market_order(
        account_id="acc1",
        bot_id=None,
        symbol="BTCUSDT",
        side=OrderSide.BUY,
        quantity=Decimal("0.001"),
        market_price=Decimal("50000"),
        client_order_id="c1",
    )
    assert order2.id == order.id


@pytest.mark.asyncio
async def test_demo_executor_sell_realizes_pnl(db_session):
    ex = DemoExecutor(db_session)
    await ex.execute_market_order(
        account_id="acc2",
        bot_id=None,
        symbol="BTCUSDT",
        side=OrderSide.BUY,
        quantity=Decimal("0.001"),
        market_price=Decimal("50000"),
        client_order_id="buy1",
    )
    await db_session.commit()
    order = await ex.execute_market_order(
        account_id="acc2",
        bot_id=None,
        symbol="BTCUSDT",
        side=OrderSide.SELL,
        quantity=Decimal("0.001"),
        market_price=Decimal("51000"),
        client_order_id="sell1",
    )
    await db_session.commit()
    assert order.status.value == "FILLED"
    from sqlalchemy import select
    from app.models.trading import TradingPosition
    res = await db_session.execute(select(TradingPosition).where(TradingPosition.account_id == "acc2"))
    pos = res.scalar_one_or_none()
    assert pos is not None
    assert pos.realized_pnl != 0
