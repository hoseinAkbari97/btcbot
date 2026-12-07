from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any


@dataclass
class RiskConfig:
    max_quote_per_trade: Decimal = Decimal("100")
    max_total_allocated: Decimal = Decimal("500")
    max_open_positions: int = 1
    max_daily_loss: Decimal = Decimal("50")
    max_drawdown: Decimal = Decimal("100")
    min_time_between_orders_seconds: int = 60
    max_order_frequency_per_hour: int = 10
    min_order_size: Decimal = Decimal("1")
    stale_data_seconds: int = 120
    max_consecutive_errors: int = 3


@dataclass
class RiskState:
    allocated_capital: Decimal = Decimal("0")
    open_positions: int = 0
    daily_realized_loss: Decimal = Decimal("0")
    peak_equity: Decimal = Decimal("0")
    current_equity: Decimal = Decimal("0")
    last_order_time: datetime | None = None
    order_timestamps: list[datetime] = field(default_factory=list)
    consecutive_errors: int = 0
    trading_halted: bool = False
    halt_reason: str | None = None


class RiskManager:
    def __init__(self, config: RiskConfig | None = None) -> None:
        self.config = config or RiskConfig()
        self.state = RiskState()

    def update_equity(self, equity: Decimal) -> None:
        if equity > self.state.peak_equity:
            self.state.peak_equity = equity
        self.state.current_equity = equity

    def check_market_data_fresh(self, last_market_ts: datetime | None, now: datetime) -> tuple[bool, str]:
        if last_market_ts is None:
            return False, "no market data"
        if (now - last_market_ts).total_seconds() > self.config.stale_data_seconds:
            return False, "stale market data"
        return True, ""

    def check_can_trade(self, now: datetime) -> tuple[bool, str]:
        if self.state.trading_halted:
            return False, self.state.halt_reason or "trading halted"
        if self.state.consecutive_errors >= self.config.max_consecutive_errors:
            self.halt("repeated exchange errors")
            return False, "repeated exchange errors"
        drawdown = self.state.peak_equity - self.state.current_equity
        if self.state.peak_equity > 0 and drawdown > self.config.max_drawdown:
            self.halt("max drawdown exceeded")
            return False, "max drawdown exceeded"
        if self.state.daily_realized_loss >= self.config.max_daily_loss:
            self.halt("daily loss limit reached")
            return False, "daily loss limit reached"
        if self.state.last_order_time is not None:
            elapsed = (now - self.state.last_order_time).total_seconds()
            if elapsed < self.config.min_time_between_orders_seconds:
                return False, "min time between orders not met"
        recent = [t for t in self.state.order_timestamps if now - t < timedelta(hours=1)]
        if len(recent) >= self.config.max_order_frequency_per_hour:
            return False, "order frequency limit reached"
        return True, ""

    def check_new_order(
        self,
        *,
        quote_amount: Decimal,
        now: datetime,
    ) -> tuple[bool, str]:
        ok, reason = self.check_can_trade(now)
        if not ok:
            return False, reason
        if quote_amount < self.config.min_order_size:
            return False, "order below minimum size"
        if quote_amount > self.config.max_quote_per_trade:
            return False, "exceeds max quote per trade"
        if self.state.allocated_capital + quote_amount > self.config.max_total_allocated:
            return False, "exceeds total allocated capital"
        if self.state.open_positions >= self.config.max_open_positions:
            return False, "max open positions reached"
        return True, ""

    def record_order(self, now: datetime, quote_amount: Decimal) -> None:
        self.state.last_order_time = now
        self.state.order_timestamps.append(now)
        self.state.allocated_capital += quote_amount
        self.state.open_positions += 1

    def record_fill_result(self, realized_pnl: Decimal, quote_freed: Decimal) -> None:
        if realized_pnl < 0:
            self.state.daily_realized_loss += abs(realized_pnl)
        self.state.allocated_capital = max(Decimal("0"), self.state.allocated_capital - quote_freed)
        self.state.open_positions = max(0, self.state.open_positions - 1)

    def record_error(self) -> None:
        self.state.consecutive_errors += 1

    def reset_errors(self) -> None:
        self.state.consecutive_errors = 0

    def halt(self, reason: str) -> None:
        self.state.trading_halted = True
        self.state.halt_reason = reason

    def resume(self) -> None:
        self.state.trading_halted = False
        self.state.halt_reason = None
        self.state.consecutive_errors = 0

    def status(self) -> dict[str, Any]:
        return {
            "trading_halted": self.state.trading_halted,
            "halt_reason": self.state.halt_reason,
            "consecutive_errors": self.state.consecutive_errors,
            "allocated_capital": str(self.state.allocated_capital),
            "open_positions": self.state.open_positions,
            "daily_realized_loss": str(self.state.daily_realized_loss),
            "peak_equity": str(self.state.peak_equity),
            "current_equity": str(self.state.current_equity),
        }
