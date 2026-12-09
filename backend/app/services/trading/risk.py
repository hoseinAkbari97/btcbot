from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any


@dataclass
class RiskConfig:
    # position sizing / capital
    risk_per_trade: Decimal = Decimal("0.02")
    max_position_size: Decimal = Decimal("1000")
    max_capital_allocation: Decimal = Decimal("500")
    max_simultaneous_positions: int = 1
    max_total_allocated: Decimal = Decimal("500")
    max_total_account_exposure: Decimal = Decimal("1000")
    max_exposure_per_market: Decimal = Decimal("500")
    # loss limits
    max_daily_loss: Decimal = Decimal("50")
    max_drawdown: Decimal = Decimal("100")
    max_consecutive_losses: int = 5
    # brackets
    stop_loss_pct: Decimal | None = Decimal("2")
    take_profit_pct: Decimal | None = Decimal("4")
    risk_reward_ratio: Decimal | None = None
    trailing_stop: bool = False
    trailing_stop_pct: Decimal | None = None
    # frequency / timing
    min_time_between_orders_seconds: int = 60
    max_order_frequency_per_hour: int = 10
    cooldown_between_trades_seconds: int = 0
    # order constraints
    max_quote_per_trade: Decimal = Decimal("100")
    min_order_size: Decimal = Decimal("1")
    stale_data_seconds: int = 120
    max_consecutive_errors: int = 3

    DECIMAL_FIELDS = frozenset(
        {
            "risk_per_trade",
            "max_position_size",
            "max_capital_allocation",
            "max_total_allocated",
            "max_total_account_exposure",
            "max_exposure_per_market",
            "max_daily_loss",
            "max_drawdown",
            "stop_loss_pct",
            "take_profit_pct",
            "risk_reward_ratio",
            "trailing_stop_pct",
            "max_quote_per_trade",
            "min_order_size",
        }
    )
    INT_FIELDS = frozenset(
        {
            "max_simultaneous_positions",
            "max_consecutive_losses",
            "min_time_between_orders_seconds",
            "max_order_frequency_per_hour",
            "cooldown_between_trades_seconds",
            "stale_data_seconds",
            "max_consecutive_errors",
        }
    )

    @classmethod
    def _coerce(cls, field_name: str, value: Any) -> Any:
        if field_name in cls.DECIMAL_FIELDS:
            return value if isinstance(value, Decimal) else Decimal(str(value))
        if field_name in cls.INT_FIELDS:
            return int(value)
        return value

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "RiskConfig":
        if not data:
            return cls()
        kwargs: dict[str, Any] = {}
        for field_name in cls.__dataclass_fields__:
            if field_name in data and data[field_name] is not None:
                kwargs[field_name] = cls._coerce(field_name, data[field_name])
        # backward-compat aliases
        if "max_open_positions" in data:
            kwargs.setdefault("max_simultaneous_positions", data["max_open_positions"])
        if "max_total_allocated" in data:
            kwargs.setdefault("max_capital_allocation", data["max_total_allocated"])
        if "cooldown_between_trades" in data:
            kwargs.setdefault("cooldown_between_trades_seconds", data["cooldown_between_trades"])
        return cls(**kwargs)

    def to_dict(self) -> dict[str, Any]:
        from dataclasses import asdict

        return asdict(self)

    def merged_with(self, overrides: dict[str, Any] | None) -> "RiskConfig":
        if not overrides:
            return self
        base = self.to_dict()
        for k, v in overrides.items():
            if v is not None:
                base[k] = v
        return RiskConfig.from_dict(base)

    def validate_proposed_stop(self, proposed_stop_pct: float | None) -> tuple[bool, str]:
        if proposed_stop_pct is None or self.stop_loss_pct is None:
            return True, ""
        if Decimal(str(proposed_stop_pct)) > self.stop_loss_pct:
            return False, "proposed stop exceeds configured max stop-loss"
        return True, ""


@dataclass
class RiskState:
    allocated_capital: Decimal = Decimal("0")
    open_positions: int = 0
    daily_realized_loss: Decimal = Decimal("0")
    daily_loss_date: date | None = None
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

    def _roll_daily_window(self, now: datetime) -> None:
        """Reset the daily loss counter when the UTC day changes.

        The process can outlive a calendar day (or survive a restart), so the
        counter is keyed by date instead of being reset only at construction.
        """
        today = now.date()
        if self.state.daily_loss_date is None:
            self.state.daily_loss_date = today
        elif self.state.daily_loss_date != today:
            self.state.daily_loss_date = today
            self.state.daily_realized_loss = Decimal("0")

    def check_can_trade(self, now: datetime) -> tuple[bool, str]:
        self._roll_daily_window(now)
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
        if self.state.allocated_capital + quote_amount > self.config.max_capital_allocation:
            return False, "exceeds total allocated capital"
        if self.state.open_positions >= self.config.max_simultaneous_positions:
            return False, "max open positions reached"
        if quote_amount > self.config.max_position_size:
            return False, "exceeds max position size"
        return True, ""

    def record_order(self, now: datetime, quote_amount: Decimal) -> None:
        """Legacy helper: count a submitted order and its allocation."""
        self.state.last_order_time = now
        self.state.order_timestamps.append(now)
        self.state.allocated_capital += quote_amount
        self.state.open_positions += 1

    def record_order_submitted(self, now: datetime) -> None:
        """Rate-limit bookkeeping only; allocation follows the fill."""
        self.state.last_order_time = now
        self.state.order_timestamps.append(now)

    def sync_position(
        self,
        *,
        allocated_capital: Decimal,
        is_open: bool,
        realized_delta: Decimal = Decimal("0"),
        now: datetime | None = None,
    ) -> None:
        """Make risk state match executed positions after a fill/recovery."""
        self._roll_daily_window(now or datetime.now(UTC))
        self.state.allocated_capital = max(Decimal("0"), allocated_capital)
        self.state.open_positions = 1 if is_open else 0
        if realized_delta < 0:
            self.state.daily_realized_loss += abs(realized_delta)

    def record_fill_result(
        self, realized_pnl: Decimal, quote_freed: Decimal, now: datetime | None = None
    ) -> None:
        self._roll_daily_window(now or datetime.now(UTC))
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
