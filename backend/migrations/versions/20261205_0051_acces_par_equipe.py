"""accès limité aux projets de l'équipe (réglage de l'espace) ; rôle Support du back-office

Revision ID: 0051
Revises: 0050
Create Date: 2026-12-05 22:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0051"
down_revision: str | None = "0050"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "organizations",
        sa.Column("project_scoping", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column(
        "users",
        sa.Column("platform_role", sa.String(length=20), server_default="admin", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("users", "platform_role")
    op.drop_column("organizations", "project_scoping")
