"""Add trading bot tables.

Revision ID: 20261207_0014
Revises: 20261206_0013
Create Date: 2026-12-07
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261207_0014"
down_revision: str | None = "20261206_0013"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "trading_bot_instances",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("account_id", sa.String(64), nullable=False),
        sa.Column("mode", sa.Enum("DEMO", "LIVE", name="botmode"), nullable=False),
        sa.Column("status", sa.Enum("STOPPED", "STARTING", "RUNNING", "ERROR", "STOPPING", name="botstatus"), nullable=False),
        sa.Column("strategy_name", sa.String(128), nullable=False),
        sa.Column("strategy_params", sa.Text(), nullable=True),
        sa.Column("symbol", sa.String(32), nullable=False),
        sa.Column("timeframe", sa.String(8), nullable=False),
        sa.Column("live_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("risk_config", sa.Text(), nullable=True),
        sa.Column("last_heartbeat", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("stopped_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_trading_bot_instances_account_id", "trading_bot_instances", ["account_id"])

    op.create_table(
        "trading_orders",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("bot_id", sa.String(64), sa.ForeignKey("trading_bot_instances.id"), nullable=True),
        sa.Column("account_id", sa.String(64), nullable=False),
        sa.Column("mode", sa.Enum("DEMO", "LIVE", name="botmode"), nullable=False),
        sa.Column("client_order_id", sa.String(64), nullable=False, unique=True),
        sa.Column("exchange_order_id", sa.String(64), nullable=True),
        sa.Column("symbol", sa.String(32), nullable=False),
        sa.Column("side", sa.Enum("BUY", "SELL", name="orderside"), nullable=False),
        sa.Column("order_type", sa.Enum("MARKET", "LIMIT", name="ordertype"), nullable=False),
        sa.Column("quantity", sa.Numeric(28, 12), nullable=False),
        sa.Column("price", sa.Numeric(28, 12), nullable=True),
        sa.Column("filled_quantity", sa.Numeric(28, 12), nullable=False, server_default="0"),
        sa.Column("avg_fill_price", sa.Numeric(28, 12), nullable=True),
        sa.Column("fee", sa.Numeric(28, 12), nullable=False, server_default="0"),
        sa.Column("slippage", sa.Numeric(28, 12), nullable=False, server_default="0"),
        sa.Column("status", sa.Enum("PENDING", "SUBMITTED", "PARTIALLY_FILLED", "FILLED", "CANCELED", "REJECTED", "FAILED", name="orderstatus"), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("filled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_trading_orders_bot_id", "trading_orders", ["bot_id"])
    op.create_index("ix_trading_orders_account_id", "trading_orders", ["account_id"])
    op.create_index("ix_trading_orders_client_order_id", "trading_orders", ["client_order_id"])
    op.create_index("ix_trading_orders_exchange_order_id", "trading_orders", ["exchange_order_id"])

    op.create_table(
        "trading_fills",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("order_id", sa.String(64), sa.ForeignKey("trading_orders.id"), nullable=False),
        sa.Column("quantity", sa.Numeric(28, 12), nullable=False),
        sa.Column("price", sa.Numeric(28, 12), nullable=False),
        sa.Column("fee", sa.Numeric(28, 12), nullable=False, server_default="0"),
        sa.Column("is_simulated", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_trading_fills_order_id", "trading_fills", ["order_id"])

    op.create_table(
        "trading_positions",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("account_id", sa.String(64), nullable=False),
        sa.Column("mode", sa.Enum("DEMO", "LIVE", name="botmode"), nullable=False),
        sa.Column("symbol", sa.String(32), nullable=False),
        sa.Column("side", sa.Enum("BUY", "SELL", name="orderside"), nullable=False),
        sa.Column("quantity", sa.Numeric(28, 12), nullable=False),
        sa.Column("avg_entry_price", sa.Numeric(28, 12), nullable=False),
        sa.Column("realized_pnl", sa.Numeric(28, 12), nullable=False, server_default="0"),
        sa.Column("unrealized_pnl", sa.Numeric(28, 12), nullable=False, server_default="0"),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_trading_positions_account_id", "trading_positions", ["account_id"])
    op.create_index("ix_trading_positions_symbol", "trading_positions", ["symbol"])

    op.create_table(
        "trading_signals",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("bot_id", sa.String(64), sa.ForeignKey("trading_bot_instances.id"), nullable=False),
        sa.Column("symbol", sa.String(32), nullable=False),
        sa.Column("signal", sa.String(16), nullable=False),
        sa.Column("price", sa.Numeric(28, 12), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("acted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_trading_signals_bot_id", "trading_signals", ["bot_id"])

    op.create_table(
        "trading_risk_events",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("bot_id", sa.String(64), sa.ForeignKey("trading_bot_instances.id"), nullable=True),
        sa.Column("account_id", sa.String(64), nullable=False),
        sa.Column("mode", sa.Enum("DEMO", "LIVE", name="botmode"), nullable=False),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("blocked", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_trading_risk_events_bot_id", "trading_risk_events", ["bot_id"])
    op.create_index("ix_trading_risk_events_account_id", "trading_risk_events", ["account_id"])


def downgrade() -> None:
    for t in ("trading_risk_events", "trading_signals", "trading_positions", "trading_fills", "trading_orders", "trading_bot_instances"):
        op.drop_table(t)
