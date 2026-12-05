"""suspension des membres et messagerie de l'organisation

Revision ID: 0044
Revises: 0043
Create Date: 2026-12-05 17:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from app.core import rls

revision: str = "0044"
down_revision: str | None = "0043"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TEXTS = (
    ("sender_name", 120),
    ("reply_to", 200),
    ("smtp_host", 200),
    ("smtp_user", 200),
    ("smtp_from", 200),
)


def upgrade() -> None:
    op.add_column("memberships", sa.Column("suspended_at", sa.DateTime(timezone=True)))
    op.create_table(
        "org_mail_settings",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        *(
            sa.Column(name, sa.String(length=size), server_default="", nullable=False)
            for name, size in TEXTS
        ),
        sa.Column("smtp_enabled", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("smtp_port", sa.Integer(), server_default="587", nullable=False),
        sa.Column("smtp_security", sa.String(length=10), server_default="auto", nullable=False),
        sa.Column("smtp_password", sa.Text(), server_default="", nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True)),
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
            name=op.f("fk_org_mail_settings_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_org_mail_settings")),
        sa.UniqueConstraint("organization_id", name=op.f("uq_org_mail_settings_organization_id")),
    )
    for statement in rls.enable_statements("org_mail_settings"):
        op.execute(statement)


def downgrade() -> None:
    for statement in rls.disable_statements("org_mail_settings"):
        op.execute(statement)
    op.drop_table("org_mail_settings")
    op.drop_column("memberships", "suspended_at")
