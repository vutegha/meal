"""revue des réponses aux formulaires et calcul d'un indicateur depuis un formulaire

Revision ID: 0058
Revises: 0057
Create Date: 2026-12-09 13:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0058"
down_revision: str | None = "0057"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "form_submissions",
        sa.Column("review_status", sa.String(length=20), server_default="pending", nullable=False),
    )
    op.add_column(
        "form_submissions",
        sa.Column("review_comment", sa.Text(), server_default="", nullable=False),
    )
    op.add_column("form_submissions", sa.Column("reviewed_by", sa.Uuid(), nullable=True))
    op.add_column(
        "form_submissions",
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        op.f("ix_form_submissions_reviewed_by"), "form_submissions", ["reviewed_by"], unique=False
    )
    op.create_foreign_key(
        op.f("fk_form_submissions_reviewed_by_users"),
        "form_submissions",
        "users",
        ["reviewed_by"],
        ["id"],
        ondelete="SET NULL",
    )
    op.add_column(
        "indicators",
        sa.Column("form_rule", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("indicators", "form_rule")
    op.drop_constraint(
        op.f("fk_form_submissions_reviewed_by_users"), "form_submissions", type_="foreignkey"
    )
    op.drop_index(op.f("ix_form_submissions_reviewed_by"), table_name="form_submissions")
    op.drop_column("form_submissions", "reviewed_at")
    op.drop_column("form_submissions", "reviewed_by")
    op.drop_column("form_submissions", "review_comment")
    op.drop_column("form_submissions", "review_status")
