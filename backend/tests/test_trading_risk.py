from datetime import datetime, UTC, timedelta
from decimal import Decimal

from app.services.trading.risk import RiskManager, RiskConfig


def test_risk_blocks_over_limit():
    rm = RiskManager(RiskConfig(max_quote_per_trade=Decimal("10"), max_total_allocated=Decimal("10")))
    now = datetime.now(UTC)
    ok, reason = rm.check_new_order(quote_amount=Decimal("5"), now=now)
    assert ok
    rm.record_order(now, Decimal("5"))
    ok2, reason2 = rm.check_new_order(quote_amount=Decimal("6"), now=now + timedelta(seconds=120))
    assert not ok2


def test_risk_min_time_between_orders():
    rm = RiskManager(RiskConfig(min_time_between_orders_seconds=60))
    now = datetime.now(UTC)
    rm.record_order(now, Decimal("1"))
    ok, reason = rm.check_new_order(quote_amount=Decimal("1"), now=now + timedelta(seconds=10))
    assert not ok
    assert "min time" in reason


def test_risk_daily_loss_halts():
    rm = RiskManager(RiskConfig(max_daily_loss=Decimal("5")))
    rm.state.daily_realized_loss = Decimal("5")
    ok, reason = rm.check_can_trade(datetime.now(UTC))
    assert not ok


def test_daily_loss_resets_at_utc_midnight():
    rm = RiskManager(RiskConfig(max_daily_loss=Decimal("5")))
    yesterday = datetime(2026, 12, 8, 23, 0, tzinfo=UTC)
    rm.record_fill_result(Decimal("-5"), Decimal("0"), now=yesterday)
    assert rm.state.daily_realized_loss == Decimal("5")
    ok, _ = rm.check_can_trade(datetime(2026, 12, 8, 23, 30, tzinfo=UTC))
    assert not ok
    # The counter rolls over, but a latched halt still needs an operator resume.
    ok, _ = rm.check_can_trade(datetime(2026, 12, 9, 0, 1, tzinfo=UTC))
    assert not ok
    assert rm.state.daily_realized_loss == Decimal("0")
    rm.resume()
    ok, _ = rm.check_can_trade(datetime(2026, 12, 9, 0, 2, tzinfo=UTC))
    assert ok


def test_risk_emergency_halt():
    rm = RiskManager()
    rm.halt("emergency")
    ok, reason = rm.check_can_trade(datetime.now(UTC))
    assert not ok
    rm.resume()
    ok2, _ = rm.check_can_trade(datetime.now(UTC))
    assert ok2


def test_stale_data():
    rm = RiskManager(RiskConfig(stale_data_seconds=10))
    now = datetime.now(UTC)
    fresh, _ = rm.check_market_data_fresh(now - timedelta(seconds=20), now)
    assert not fresh
