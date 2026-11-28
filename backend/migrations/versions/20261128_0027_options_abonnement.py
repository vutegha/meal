"""options d'abonnement

Une option (par exemple la rédaction de projets) s'ajoute à n'importe quelle formule et se paie à
part : son état est gardé sur l'abonnement, et chaque paiement dit quelle option il règle.

Revision ID: 0027
Revises: 0026
Create Date: 2026-11-28 15:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0027"
down_revision: str | None = "0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "subscriptions",
        sa.Column(
            "addons",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
    )
    op.add_column("payments", sa.Column("addon", sa.String(length=40), nullable=True))


def downgrade() -> None:
    op.drop_column("payments", "addon")
    op.drop_column("subscriptions", "addons")
