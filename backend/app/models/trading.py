from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from enum import Enum

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class BotMode(str, Enum):
    DEMO = "DEMO"
    LIVE = "LIVE"


class BotStatus(str, Enum):
    STOPPED = "STOPPED"
    STARTING = "STARTING"
    RUNNING = "RUNNING"
    ERROR = "ERROR"
    STOPPING = "STOPPING"


class OrderSide(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class OrderType(str, Enum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"


class OrderStatus(str, Enum):
    PENDING = "PENDING"
    SUBMITTED = "SUBMITTED"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    FILLED = "FILLED"
    CANCELED = "CANCELED"
    EXPIRED = "EXPIRED"
    REJECTED = "REJECTED"
    FAILED = "FAILED"


class TradingBotInstance(Base, TimestampMixin):
    __tablename__ = "trading_bot_instances"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    account_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    mode: Mapped[BotMode] = mapped_column(SAEnum(BotMode), nullable=False)
    status: Mapped[BotStatus] = mapped_column(SAEnum(BotStatus), nullable=False, default=BotStatus.STOPPED)
    strategy_name: Mapped[str] = mapped_column(String(128), nullable=False)
    strategy_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    strategy_source_fingerprint: Mapped[str | None] = mapped_column(String(128), nullable=True)
    strategy_params: Mapped[str | None] = mapped_column(Text, nullable=True)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False)
    timeframe: Mapped[str] = mapped_column(String(8), nullable=False)
    live_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    risk_config: Mapped[str | None] = mapped_column(Text, nullable=True)
    initial_capital: Mapped[Decimal] = mapped_column(Numeric(28, 12), nullable=False, default=Decimal("1000"))
    execution_config: Mapped[str | None] = mapped_column(Text, nullable=True)
    strategy_state: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_heartbeat: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    stopped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    orders: Mapped[list["TradingOrder"]] = relationship(back_populates="bot", cascade="all, delete-orphan")


class TradingOrder(Base, TimestampMixin):
    __tablename__ = "trading_orders"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    bot_id: Mapped[str | None] = mapped_column(ForeignKey("trading_bot_instances.id"), nullable=True, index=True)
    account_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    mode: Mapped[BotMode] = mapped_column(SAEnum(BotMode), nullable=False)
    client_order_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    exchange_order_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False)
    side: Mapped[OrderSide] = mapped_column(SAEnum(OrderSide), nullable=False)
    order_type: Mapped[OrderType] = mapped_column(SAEnum(OrderType), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(28, 12), nullable=False)
    price: Mapped[Decimal | None] = mapped_column(Numeric(28, 12), nullable=True)
    filled_quantity: Mapped[Decimal] = mapped_column(Numeric(28, 12), nullable=False, default=Decimal("0"))
    avg_fill_price: Mapped[Decimal | None] = mapped_column(Numeric(28, 12), nullable=True)
    fee: Mapped[Decimal] = mapped_column(Numeric(28, 12), nullable=False, default=Decimal("0"))
    slippage: Mapped[Decimal] = mapped_column(Numeric(28, 12), nullable=False, default=Decimal("0"))
    status: Mapped[OrderStatus] = mapped_column(SAEnum(OrderStatus), nullable=False, default=OrderStatus.PENDING)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    risk_config_snapshot: Mapped[str | None] = mapped_column(Text, nullable=True)
    fee_role: Mapped[str | None] = mapped_column(String(8), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    filled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    bot: Mapped[TradingBotInstance | None] = relationship(back_populates="orders")
    fills: Mapped[list["TradingFill"]] = relationship(back_populates="order", cascade="all, delete-orphan")


class TradingFill(Base, TimestampMixin):
    __tablename__ = "trading_fills"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("trading_orders.id"), nullable=False, index=True)
    quantity: Mapped[Decimal] = mapped_column(Numeric(28, 12), nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(28, 12), nullable=False)
    fee: Mapped[Decimal] = mapped_column(Numeric(28, 12), nullable=False, default=Decimal("0"))
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    order: Mapped[TradingOrder] = relationship(back_populates="fills")


class TradingPosition(Base, TimestampMixin):
    __tablename__ = "trading_positions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    bot_id: Mapped[str | None] = mapped_column(ForeignKey("trading_bot_instances.id"), nullable=True, index=True)
    account_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    mode: Mapped[BotMode] = mapped_column(SAEnum(BotMode), nullable=False)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    side: Mapped[OrderSide] = mapped_column(SAEnum(OrderSide), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(28, 12), nullable=False)
    avg_entry_price: Mapped[Decimal] = mapped_column(Numeric(28, 12), nullable=False)
    realized_pnl: Mapped[Decimal] = mapped_column(Numeric(28, 12), nullable=False, default=Decimal("0"))
    unrealized_pnl: Mapped[Decimal] = mapped_column(Numeric(28, 12), nullable=False, default=Decimal("0"))
    entry_fee: Mapped[Decimal] = mapped_column(Numeric(28, 12), nullable=False, default=Decimal("0"))
    exit_fee: Mapped[Decimal] = mapped_column(Numeric(28, 12), nullable=False, default=Decimal("0"))
    gross_pnl: Mapped[Decimal | None] = mapped_column(Numeric(28, 12), nullable=True)
    net_pnl: Mapped[Decimal | None] = mapped_column(Numeric(28, 12), nullable=True)
    exit_price: Mapped[Decimal | None] = mapped_column(Numeric(28, 12), nullable=True)
    exit_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)
    holding_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stop_price: Mapped[Decimal | None] = mapped_column(Numeric(28, 12), nullable=True)
    target_price: Mapped[Decimal | None] = mapped_column(Numeric(28, 12), nullable=True)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class TradingSignal(Base, TimestampMixin):
    __tablename__ = "trading_signals"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    bot_id: Mapped[str] = mapped_column(ForeignKey("trading_bot_instances.id"), nullable=False, index=True)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False)
    signal: Mapped[str] = mapped_column(String(16), nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(28, 12), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    acted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class RiskEvent(Base, TimestampMixin):
    __tablename__ = "trading_risk_events"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    bot_id: Mapped[str | None] = mapped_column(ForeignKey("trading_bot_instances.id"), nullable=True, index=True)
    account_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    mode: Mapped[BotMode] = mapped_column(SAEnum(BotMode), nullable=False)
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    blocked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class TradingEvent(Base, TimestampMixin):
    __tablename__ = "trading_events"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    bot_id: Mapped[str | None] = mapped_column(ForeignKey("trading_bot_instances.id"), nullable=True, index=True)
    account_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    correlation_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    market: Mapped[str | None] = mapped_column(String(32), nullable=True)
    mode: Mapped[BotMode | None] = mapped_column(SAEnum(BotMode), nullable=True)
    strategy_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    strategy_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    config_ref: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload: Mapped[str | None] = mapped_column(Text, nullable=True)
