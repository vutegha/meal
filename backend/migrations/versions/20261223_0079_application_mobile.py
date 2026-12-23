"""Application mobile : session longue, notifications, signaler et bloquer dans la discussion

Revision ID: 0079
Revises: 0078
Create Date: 2026-12-23 21:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from app.core import rls

revision: str = "0079"
down_revision: str | None = "0078"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _base() -> tuple[sa.Column[object], ...]:
    return (
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )


def _to(table: str, column: str, target: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column], [f"{target}.id"], name=op.f(f"fk_{table}_{column}_{target}"), ondelete="CASCADE"
    )


def upgrade() -> None:
    op.add_column(
        "user_sessions",
        sa.Column("from_app", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.add_column(
        "notifications", sa.Column("pushed_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_table(
        "push_devices",
        *_base(),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("token", sa.String(length=512), nullable=False),
        sa.Column("platform", sa.String(length=10), nullable=False),
        _to("push_devices", "user_id", "users"),
        _to("push_devices", "session_id", "user_sessions"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_push_devices")),
        sa.UniqueConstraint("session_id", name=op.f("uq_push_devices_session_id")),
        sa.UniqueConstraint("token", name=op.f("uq_push_devices_token")),
    )
    op.create_index(op.f("ix_push_devices_user_id"), "push_devices", ["user_id"])
    op.create_table(
        "chat_reports",
        *_base(),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("message_id", sa.Uuid(), nullable=False),
        sa.Column("reporter_id", sa.Uuid(), nullable=False),
        sa.Column("reason", sa.String(length=20), nullable=False),
        _to("chat_reports", "organization_id", "organizations"),
        _to("chat_reports", "message_id", "chat_messages"),
        _to("chat_reports", "reporter_id", "users"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_chat_reports")),
        sa.UniqueConstraint("message_id", "reporter_id", name=op.f("uq_chat_reports_message_id")),
    )
    op.create_index(op.f("ix_chat_reports_organization_id"), "chat_reports", ["organization_id"])
    op.create_index(op.f("ix_chat_reports_reporter_id"), "chat_reports", ["reporter_id"])
    op.create_table(
        "chat_blocks",
        *_base(),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("blocked_id", sa.Uuid(), nullable=False),
        _to("chat_blocks", "organization_id", "organizations"),
        _to("chat_blocks", "user_id", "users"),
        _to("chat_blocks", "blocked_id", "users"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_chat_blocks")),
        sa.UniqueConstraint(
            "organization_id", "user_id", "blocked_id", name=op.f("uq_chat_blocks_organization_id")
        ),
    )
    op.create_index(op.f("ix_chat_blocks_user_id"), "chat_blocks", ["user_id"])
    op.create_index(op.f("ix_chat_blocks_blocked_id"), "chat_blocks", ["blocked_id"])
    for table in ("chat_reports", "chat_blocks"):
        for statement in rls.enable_statements(table):
            op.execute(statement)


def downgrade() -> None:
    op.drop_table("chat_blocks")
    op.drop_table("chat_reports")
    op.drop_table("push_devices")
    op.drop_column("notifications", "pushed_at")
    op.drop_column("user_sessions", "from_app")
