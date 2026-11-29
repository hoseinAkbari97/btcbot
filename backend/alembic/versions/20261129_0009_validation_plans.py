"""Add immutable temporal validation plans and fold records.

Revision ID: 20261129_0009
Revises: 20261128_0008
Create Date: 2026-11-29

Plan design payloads are append-only. Lifecycle and verification state are
separate columns so no fold result can rewrite the frozen design.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261129_0009"
down_revision: str | None = "20261128_0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "validation_plans",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("plan_id", sa.String(36), nullable=False),
        sa.Column("schema_version", sa.String(16), nullable=False),
        sa.Column("plan_fingerprint", sa.String(64), nullable=False),
        sa.Column("plan", sa.JSON(), nullable=False),
        sa.Column("authorization_reference", sa.String(128), nullable=True),
        sa.Column(
            "authorization_status",
            sa.String(32),
            nullable=False,
            server_default="unavailable",
        ),
        sa.Column(
            "execution_state",
            sa.String(48),
            nullable=False,
            server_default="plan_created",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint("plan_id", name="uq_validation_plans_plan_id"),
    )
    op.create_index("ix_validation_plans_created_at", "validation_plans", ["created_at"])

    op.create_table(
        "validation_folds",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "plan_id",
            sa.String(36),
            sa.ForeignKey("validation_plans.plan_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("plan_fingerprint", sa.String(64), nullable=False),
        sa.Column("fold_index", sa.Integer(), nullable=False),
        sa.Column("partition", sa.JSON(), nullable=False),
        sa.Column("excluded", sa.JSON(), nullable=False),
        sa.Column("warnings", sa.JSON(), nullable=False),
        sa.Column("dataset_fingerprint", sa.String(64), nullable=False),
        sa.Column("configuration_fingerprint", sa.String(64), nullable=False),
        sa.Column("strategy_name", sa.String(80), nullable=False),
        sa.Column("strategy_version", sa.String(80), nullable=False),
        sa.Column(
            "run_id",
            sa.String(36),
            sa.ForeignKey("backtest_runs.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "report_id",
            sa.String(36),
            sa.ForeignKey("evaluation_reports.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "verification_status",
            sa.String(32),
            nullable=False,
            server_default="unavailable",
        ),
        sa.Column(
            "execution_status",
            sa.String(32),
            nullable=False,
            server_default="new",
        ),
        sa.Column("failure_reason", sa.String(512), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint(
            "plan_id", "fold_index", name="uq_validation_folds_plan_fold"
        ),
    )
    op.create_index("ix_validation_folds_run_id", "validation_folds", ["run_id"])


def downgrade() -> None:
    op.drop_index("ix_validation_folds_run_id", table_name="validation_folds")
    op.drop_table("validation_folds")
    op.drop_index("ix_validation_plans_created_at", table_name="validation_plans")
    op.drop_table("validation_plans")
