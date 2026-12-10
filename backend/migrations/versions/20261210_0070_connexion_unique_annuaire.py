"""Connexion unique par l'annuaire de l'organisation (OpenID Connect, C12).

Revision ID: 0070
Revises: 0069
Create Date: 2026-12-10 16:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.core import rls

revision: str = "0070"
down_revision: str | None = "0069"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "org_sso",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("issuer", sa.String(length=500), nullable=False),
        sa.Column("client_id", sa.String(length=300), nullable=False),
        sa.Column("client_secret", sa.Text(), nullable=False),
        sa.Column("domains", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("verified_domains", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("verification_token", sa.String(length=64), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("enforced", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("auto_provision", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("default_role", sa.String(length=30), nullable=False),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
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
            name=op.f("fk_org_sso_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_org_sso")),
    )
    op.create_index(op.f("ix_org_sso_organization_id"), "org_sso", ["organization_id"], unique=True)
    for statement in rls.enable_statements("org_sso"):
        op.execute(statement)


def downgrade() -> None:
    for statement in rls.disable_statements("org_sso"):
        op.execute(statement)
    op.drop_index(op.f("ix_org_sso_organization_id"), table_name="org_sso")
    op.drop_table("org_sso")
