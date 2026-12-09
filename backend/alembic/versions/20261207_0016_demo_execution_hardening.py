"""Add execution-simulation and recovery columns.

Revision ID: 20261207_0016
Revises: 20261207_0015
Create Date: 2026-12-07
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261207_0016"
down_revision: str | None = "20261207_0015"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "trading_bot_instances",
        sa.Column("initial_capital", sa.Numeric(28, 12), nullable=False, server_default="1000"),
    )
    op.add_column("trading_bot_instances", sa.Column("execution_config", sa.Text(), nullable=True))
    op.add_column("trading_bot_instances", sa.Column("strategy_state", sa.Text(), nullable=True))

    op.add_column("trading_orders", sa.Column("fee_role", sa.String(8), nullable=True))
    op.add_column("trading_orders", sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True))

    op.add_column(
        "trading_positions",
        sa.Column("entry_fee", sa.Numeric(28, 12), nullable=False, server_default="0"),
    )
    op.add_column(
        "trading_positions",
        sa.Column("exit_fee", sa.Numeric(28, 12), nullable=False, server_default="0"),
    )
    op.add_column("trading_positions", sa.Column("gross_pnl", sa.Numeric(28, 12), nullable=True))
    op.add_column("trading_positions", sa.Column("net_pnl", sa.Numeric(28, 12), nullable=True))
    op.add_column("trading_positions", sa.Column("exit_price", sa.Numeric(28, 12), nullable=True))
    op.add_column("trading_positions", sa.Column("exit_reason", sa.String(64), nullable=True))
    op.add_column("trading_positions", sa.Column("holding_seconds", sa.Integer(), nullable=True))
    op.add_column("trading_positions", sa.Column("stop_price", sa.Numeric(28, 12), nullable=True))
    op.add_column("trading_positions", sa.Column("target_price", sa.Numeric(28, 12), nullable=True))


def downgrade() -> None:
    for column in (
        "target_price",
        "stop_price",
        "holding_seconds",
        "exit_reason",
        "exit_price",
        "net_pnl",
        "gross_pnl",
        "exit_fee",
        "entry_fee",
    ):
        op.drop_column("trading_positions", column)
    op.drop_column("trading_orders", "expires_at")
    op.drop_column("trading_orders", "fee_role")
    op.drop_column("trading_bot_instances", "strategy_state")
    op.drop_column("trading_bot_instances", "execution_config")
    op.drop_column("trading_bot_instances", "initial_capital")
