"""Add EXPIRED to the orderstatus enum.

Revision ID: 20261209_0017
Revises: 20261207_0016
Create Date: 2026-12-09
"""

from collections.abc import Sequence

from alembic import op

revision: str = "20261209_0017"
down_revision: str | None = "20261207_0016"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    # Postgres native enums need the new value before the executor can write
    # it; SQLite stores the value as text and needs no change.
    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TYPE orderstatus ADD VALUE IF NOT EXISTS 'EXPIRED'")


def downgrade() -> None:
    # Postgres cannot remove a value from an existing enum type.
    pass
