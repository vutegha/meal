"""propositions reportées de « Ma journée »

Revision ID: 0040
Revises: 0039
Create Date: 2026-12-05 13:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from app.core import rls

revision: str = "0040"
down_revision: str | None = "0039"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "day_snoozes",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("item_key", sa.String(length=200), nullable=False),
        sa.Column("until", sa.Date(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_day_snoozes_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_day_snoozes_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_day_snoozes")),
        sa.UniqueConstraint(
            "user_id", "organization_id", "item_key", name=op.f("uq_day_snoozes_user_id")
        ),
    )
    op.create_index(op.f("ix_day_snoozes_organization_id"), "day_snoozes", ["organization_id"])
    op.create_index(op.f("ix_day_snoozes_user_id"), "day_snoozes", ["user_id"])
    for statement in rls.enable_statements("day_snoozes"):
        op.execute(statement)


def downgrade() -> None:
    for statement in rls.disable_statements("day_snoozes"):
        op.execute(statement)
    op.drop_table("day_snoozes")
