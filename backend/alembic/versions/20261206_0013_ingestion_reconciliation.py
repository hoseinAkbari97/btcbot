"""Record import provenance and reconciliation outcome on quality reports.

Revision ID: 20261206_0013
Revises: 20261206_0012
Create Date: 2026-12-06

Both columns are additive and nullable. A historical report keeps null values,
which means "never reconciled" rather than "reconciled successfully".
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261206_0013"
down_revision: str | None = "20261206_0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "data_quality_reports",
        sa.Column("reconciliation_status", sa.String(32), nullable=True),
    )
    op.add_column(
        "data_quality_reports",
        sa.Column("importer_version", sa.String(32), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("data_quality_reports", "importer_version")
    op.drop_column("data_quality_reports", "reconciliation_status")
