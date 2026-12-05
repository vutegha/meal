"""double authentification : code par e-mail et clés d'accès (passkeys)

Revision ID: 0045
Revises: 0044
Create Date: 2026-12-05 17:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0045"
down_revision: str | None = "0044"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("email_otp_enabled_at", sa.DateTime(timezone=True)))
    op.add_column("users", sa.Column("email_otp_hash", sa.String(length=64)))
    op.add_column("users", sa.Column("email_otp_expires_at", sa.DateTime(timezone=True)))
    op.add_column("users", sa.Column("email_otp_sent_at", sa.DateTime(timezone=True)))
    op.add_column(
        "users",
        sa.Column("email_otp_attempts", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "users",
        sa.Column("has_passkeys", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.create_table(
        "passkeys",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("credential_id", sa.LargeBinary(), nullable=False),
        sa.Column("public_key", sa.LargeBinary(), nullable=False),
        sa.Column("sign_count", sa.BigInteger(), nullable=False),
        sa.Column(
            "transports",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True)),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_passkeys_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_passkeys")),
        sa.UniqueConstraint("credential_id", name=op.f("uq_passkeys_credential_id")),
    )
    op.create_index(op.f("ix_passkeys_user_id"), "passkeys", ["user_id"])


def downgrade() -> None:
    op.drop_table("passkeys")
    for column in (
        "has_passkeys",
        "email_otp_attempts",
        "email_otp_sent_at",
        "email_otp_expires_at",
        "email_otp_hash",
        "email_otp_enabled_at",
    ):
        op.drop_column("users", column)
