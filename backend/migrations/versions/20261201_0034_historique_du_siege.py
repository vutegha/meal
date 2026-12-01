"""historique du siège social

Anciennes adresses du siège de l'éditeur, avec la date du changement, gardées sur la ligne de
la plateforme et reprises dans les mentions légales.

Revision ID: 0034
Revises: 0033
Create Date: 2026-12-01 15:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0034"
down_revision: str | None = "0033"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "invoice_settings",
        sa.Column(
            "head_office_history",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("invoice_settings", "head_office_history")
