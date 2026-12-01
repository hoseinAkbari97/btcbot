"""Add optional immutable hypothesis binding to experiments.

Revision ID: 20261201_0011
Revises: 20261129_0010
Create Date: 2026-12-01

This is an additive pre-registration control. Historical experiments keep all
new columns null; no backfill, rewrite, authorization change or execution path
is introduced.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261201_0011"
down_revision: str | None = "20261129_0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("experiments", sa.Column("hypothesis_id", sa.String(36), nullable=True))
    op.add_column(
        "experiments", sa.Column("hypothesis_version", sa.Integer(), nullable=True)
    )
    op.add_column(
        "experiments",
        sa.Column("hypothesis_definition_fingerprint", sa.String(64), nullable=True),
    )
    op.create_index(
        "ix_experiments_hypothesis_version",
        "experiments",
        ["hypothesis_id", "hypothesis_version"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_experiments_hypothesis_version", table_name="experiments")
    op.drop_column("experiments", "hypothesis_definition_fingerprint")
    op.drop_column("experiments", "hypothesis_version")
    op.drop_column("experiments", "hypothesis_id")
