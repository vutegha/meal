"""Enregistrements audio : compte rendu validé, audio effacé, envoi depuis l'application

Revision ID: 0080
Revises: 0079
Create Date: 2026-12-24 08:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0080"
down_revision: str | None = "0079"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "activity_recordings"


def upgrade() -> None:
    for name in ("minutes_validated_at", "audio_deleted_at"):
        op.add_column(TABLE, sa.Column(name, sa.DateTime(timezone=True), nullable=True))
    op.add_column(TABLE, sa.Column("minutes_validated_by", sa.Uuid(), nullable=True))
    op.add_column(TABLE, sa.Column("client_uuid", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_activity_recordings_minutes_validated_by_users"),
        TABLE,
        "users",
        ["minutes_validated_by"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_unique_constraint(op.f("uq_activity_recordings_client_uuid"), TABLE, ["client_uuid"])


def downgrade() -> None:
    op.drop_constraint(op.f("uq_activity_recordings_client_uuid"), TABLE)
    op.drop_constraint(op.f("fk_activity_recordings_minutes_validated_by_users"), TABLE)
    for name in ("client_uuid", "minutes_validated_by", "audio_deleted_at", "minutes_validated_at"):
        op.drop_column(TABLE, name)
