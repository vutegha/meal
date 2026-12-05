"""validation de l'adresse e-mail à l'inscription, planning par e-mail

Revision ID: 0046
Revises: 0045
Create Date: 2026-12-05 18:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0046"
down_revision: str | None = "0045"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Comptes existants : tenus pour confirmés (date de la migration).
    op.add_column(
        "users",
        sa.Column("email_verified_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.add_column(
        "users",
        sa.Column("email_planning", sa.Boolean(), server_default=sa.true(), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("users", "email_planning")
    op.drop_column("users", "email_verified_at")
