"""Add trading events and virtual portfolio attribution.

Revision ID: 20261207_0015
Revises: 20261207_0014
Create Date: 2026-12-07
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261207_0015"
down_revision: str | None = "20261207_0014"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("trading_bot_instances", sa.Column("strategy_version", sa.String(64), nullable=True))
    op.add_column("trading_bot_instances", sa.Column("strategy_source_fingerprint", sa.String(128), nullable=True))

    op.add_column("trading_orders", sa.Column("risk_config_snapshot", sa.Text(), nullable=True))

    if op.get_bind().dialect.name == "sqlite":
        with op.batch_alter_table("trading_positions") as batch:
            batch.add_column(sa.Column("bot_id", sa.String(64), nullable=True))
            batch.create_index("ix_trading_positions_bot_id", ["bot_id"])
    else:
        op.add_column("trading_positions", sa.Column("bot_id", sa.String(64), sa.ForeignKey("trading_bot_instances.id"), nullable=True))
        op.create_index("ix_trading_positions_bot_id", "trading_positions", ["bot_id"])

    mode_type = (
        postgresql.ENUM("DEMO", "LIVE", name="botmode", create_type=False)
        if op.get_bind().dialect.name == "postgresql"
        else sa.Enum("DEMO", "LIVE", name="botmode")
    )
    op.create_table(
        "trading_events",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("bot_id", sa.String(64), sa.ForeignKey("trading_bot_instances.id"), nullable=True),
        sa.Column("account_id", sa.String(64), nullable=True),
        sa.Column("correlation_id", sa.String(64), nullable=True),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("market", sa.String(32), nullable=True),
        sa.Column("mode", mode_type, nullable=True),
        sa.Column("strategy_name", sa.String(128), nullable=True),
        sa.Column("strategy_version", sa.String(64), nullable=True),
        sa.Column("config_ref", sa.Text(), nullable=True),
        sa.Column("payload", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_trading_events_timestamp", "trading_events", ["timestamp"])
    op.create_index("ix_trading_events_bot_id", "trading_events", ["bot_id"])
    op.create_index("ix_trading_events_account_id", "trading_events", ["account_id"])
    op.create_index("ix_trading_events_correlation_id", "trading_events", ["correlation_id"])
    op.create_index("ix_trading_events_event_type", "trading_events", ["event_type"])


def downgrade() -> None:
    op.drop_table("trading_events")
    if op.get_bind().dialect.name == "sqlite":
        with op.batch_alter_table("trading_positions") as batch:
            batch.drop_index("ix_trading_positions_bot_id")
            batch.drop_column("bot_id")
    else:
        op.drop_index("ix_trading_positions_bot_id", table_name="trading_positions")
        op.drop_column("trading_positions", "bot_id")
    op.drop_column("trading_orders", "risk_config_snapshot")
    op.drop_column("trading_bot_instances", "strategy_source_fingerprint")
    op.drop_column("trading_bot_instances", "strategy_version")
