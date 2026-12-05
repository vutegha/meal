"""envoi SMTP de l'organisation par OAuth (Microsoft 365, Google Workspace)

Revision ID: 0048
Revises: 0047
Create Date: 2026-12-05 19:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0048"
down_revision: str | None = "0047"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TEXTS = (("smtp_auth", 10, "password"), ("oauth_provider", 20, ""), ("oauth_email", 320, ""))


def upgrade() -> None:
    for name, size, default in TEXTS:
        op.add_column(
            "org_mail_settings",
            sa.Column(name, sa.String(length=size), server_default=default, nullable=False),
        )
    op.add_column(
        "org_mail_settings",
        sa.Column("oauth_refresh_token", sa.Text(), server_default="", nullable=False),
    )
    op.add_column("org_mail_settings", sa.Column("oauth_connected_at", sa.DateTime(timezone=True)))


def downgrade() -> None:
    for name in ("oauth_connected_at", "oauth_refresh_token", "oauth_email", "oauth_provider"):
        op.drop_column("org_mail_settings", name)
    op.drop_column("org_mail_settings", "smtp_auth")
