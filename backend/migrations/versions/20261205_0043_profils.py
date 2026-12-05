"""profil de l'organisation et profil des membres

Revision ID: 0043
Revises: 0042
Create Date: 2026-12-05 16:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0043"
down_revision: str | None = "0042"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ORGANIZATION = (
    ("acronym", 40),
    ("country", 80),
    ("city", 120),
    ("address", 300),
    ("phone", 40),
    ("email", 200),
    ("website", 200),
)
MEMBER = (("job_title", 120), ("duty_station", 120))


def upgrade() -> None:
    for name, size in ORGANIZATION:
        op.add_column(
            "organizations",
            sa.Column(name, sa.String(size), server_default="", nullable=False),
        )
    op.add_column(
        "organizations", sa.Column("description", sa.Text(), server_default="", nullable=False)
    )
    for name, size in MEMBER:
        op.add_column(
            "memberships", sa.Column(name, sa.String(size), server_default="", nullable=False)
        )
    op.add_column(
        "memberships",
        sa.Column(
            "skills",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("memberships", "skills")
    for name, _ in MEMBER:
        op.drop_column("memberships", name)
    op.drop_column("organizations", "description")
    for name, _ in ORGANIZATION:
        op.drop_column("organizations", name)
