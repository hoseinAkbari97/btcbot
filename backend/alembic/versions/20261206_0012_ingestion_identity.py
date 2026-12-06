"""Add canonical identity fields to ingestion quality reports.

Revision ID: 20261206_0012
Revises: 20261201_0011
Create Date: 2026-12-06

The identity is additive and nullable. Historical reports cannot be assigned a
fingerprint after the fact: null means the ingestion identity is unknown, not
that an older provider pull is equivalent to a named dataset file.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261206_0012"
down_revision: str | None = "20261201_0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "data_quality_reports",
        sa.Column("content_fingerprint", sa.String(64), nullable=True),
    )
    op.add_column(
        "data_quality_reports",
        sa.Column("fingerprint_version", sa.String(16), nullable=True),
    )
    op.add_column(
        "data_quality_reports",
        sa.Column("dataset_file_sha256", sa.String(64), nullable=True),
    )
    op.add_column(
        "data_quality_reports",
        sa.Column("import_kind", sa.String(32), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("data_quality_reports", "import_kind")
    op.drop_column("data_quality_reports", "dataset_file_sha256")
    op.drop_column("data_quality_reports", "fingerprint_version")
    op.drop_column("data_quality_reports", "content_fingerprint")
