"""rapports périodiques : revue technique MEAL, envoi au bailleur ; échéances de rapportage

Revision ID: 0059
Revises: 0058
Create Date: 2026-12-09 14:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0059"
down_revision: str | None = "0058"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

USERS = (
    ("reviewed_by", "fk_periodic_reports_reviewed_by_users"),
    ("sent_by", "fk_periodic_reports_sent_by_users"),
)


def upgrade() -> None:
    for column, fk in USERS:
        op.add_column("periodic_reports", sa.Column(column, sa.Uuid(), nullable=True))
        op.create_index(f"ix_periodic_reports_{column}", "periodic_reports", [column])
        op.create_foreign_key(
            fk, "periodic_reports", "users", [column], ["id"], ondelete="SET NULL"
        )
    op.add_column(
        "periodic_reports", sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "periodic_reports", sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("periodic_reports", sa.Column("sent_version", sa.Integer(), nullable=True))
    op.add_column(
        "periodic_reports",
        sa.Column("sent_to", sa.String(length=300), server_default="", nullable=False),
    )
    for column in ("sent_note", "donor_feedback"):
        op.add_column(
            "periodic_reports", sa.Column(column, sa.Text(), server_default="", nullable=False)
        )
    op.add_column(
        "periodic_reports",
        sa.Column("donor_feedback_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "organizations",
        sa.Column(
            "report_review_required", sa.Boolean(), server_default=sa.false(), nullable=False
        ),
    )
    op.add_column(
        "projects",
        sa.Column(
            "reporting_schedule",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("projects", "reporting_schedule")
    op.drop_column("organizations", "report_review_required")
    for column in (
        "donor_feedback_at",
        "donor_feedback",
        "sent_note",
        "sent_to",
        "sent_version",
        "sent_at",
        "reviewed_at",
    ):
        op.drop_column("periodic_reports", column)
    for column, fk in USERS:
        op.drop_constraint(fk, "periodic_reports", type_="foreignkey")
        op.drop_index(f"ix_periodic_reports_{column}", table_name="periodic_reports")
        op.drop_column("periodic_reports", column)
