"""tri automatique des retours

Proposition du modèle léger (catégorie, sensibilité, urgence, résumé neutre) gardée sur un retour
reçu par SMS ou WhatsApp, à valider par une personne.

Revision ID: 0033
Revises: 0032
Create Date: 2026-12-01 14:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0033"
down_revision: str | None = "0032"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "feedback_entries",
        sa.Column("ai_triage", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("feedback_entries", "ai_triage")
