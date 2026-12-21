"""Activités répétées : plusieurs périodes au chronogramme.

Revision ID: 0073
Revises: 0072
Create Date: 2026-12-21 18:40:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0073"
down_revision: str | None = "0072"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "logframe_nodes",
        sa.Column("periods", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("logframe_nodes", "periods")
