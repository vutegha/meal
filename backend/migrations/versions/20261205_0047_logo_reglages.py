"""logo et réglages des rappels de l'organisation

Revision ID: 0047
Revises: 0046
Create Date: 2026-12-05 18:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0047"
down_revision: str | None = "0046"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DAYS = (
    ("reminder_upcoming_days", "3"),
    ("reminder_escalation_days", "7"),
    ("auto_assign_days", "14"),
)


def upgrade() -> None:
    op.add_column("organizations", sa.Column("logo", sa.LargeBinary()))
    op.add_column("organizations", sa.Column("logo_updated_at", sa.DateTime(timezone=True)))
    for name, default in DAYS:
        op.add_column(
            "organizations",
            sa.Column(name, sa.Integer(), server_default=default, nullable=False),
        )


def downgrade() -> None:
    for name, _ in DAYS:
        op.drop_column("organizations", name)
    op.drop_column("organizations", "logo_updated_at")
    op.drop_column("organizations", "logo")
