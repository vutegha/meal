"""langue des utilisateurs

Langue de l'interface choisie par chaque personne (fr, en). Vide : l'interface garde la langue
choisie sur l'appareil, le français par défaut.

Revision ID: 0029
Revises: 0028
Create Date: 2026-12-01 10:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0029"
down_revision: str | None = "0028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("language", sa.String(length=8), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "language")
