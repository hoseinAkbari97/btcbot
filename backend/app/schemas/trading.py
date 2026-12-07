from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict


class BotCreateRequest(BaseModel):
    account_id: str = "default"
    mode: str = "DEMO"
    strategy_name: str = "donchian_agent"
    strategy_params: dict[str, Any] | None = None
    symbol: str = "BTCUSDT"
    timeframe: str = "5m"
    risk_config: dict[str, Any] | None = None
    live_enabled: bool = False


class BotResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    account_id: str
    mode: str
    status: str
    strategy_name: str
    strategy_version: str | None = None
    strategy_source_fingerprint: str | None = None
    strategy_params: str | None = None
    risk_config: str | None = None
    symbol: str
    timeframe: str
    live_enabled: bool
    last_heartbeat: datetime | None = None
    last_error: str | None = None
    started_at: datetime | None = None
    stopped_at: datetime | None = None


class OrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    bot_id: str | None = None
    account_id: str
    mode: str
    client_order_id: str
    exchange_order_id: str | None = None
    symbol: str
    side: str
    order_type: str
    quantity: Decimal
    price: Decimal | None = None
    filled_quantity: Decimal
    avg_fill_price: Decimal | None = None
    fee: Decimal
    slippage: Decimal
    status: str
    error: str | None = None


class PositionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    account_id: str
    mode: str
    symbol: str
    side: str
    quantity: Decimal
    avg_entry_price: Decimal
    realized_pnl: Decimal
    unrealized_pnl: Decimal


class SignalResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    bot_id: str
    symbol: str
    signal: str
    price: Decimal
    reason: str | None = None
    acted: bool


class RiskStatusResponse(BaseModel):
    trading_halted: bool
    halt_reason: str | None = None
    consecutive_errors: int
    allocated_capital: str
    open_positions: int
    daily_realized_loss: str
    peak_equity: str
    current_equity: str
