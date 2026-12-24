"""Documents attendus d'une exécution, rapport d'étude et validation du rapport d'activité

Revision ID: 0081
Revises: 0080
Create Date: 2026-12-24 10:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0081"
down_revision: str | None = "0080"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "activity_executions"
FK = "fk_activity_executions_report_validated_by_users"
INDEX = "ix_activity_executions_report_validated_by"


def upgrade() -> None:
    op.execute("ALTER TYPE evidence_kind ADD VALUE IF NOT EXISTS 'study' AFTER 'report'")
    op.add_column(
        TABLE,
        sa.Column(
            "expected_documents",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("""'["activity_report", "progress_report"]'::jsonb"""),
            nullable=False,
        ),
    )
    op.add_column(
        TABLE, sa.Column("report_validated_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(TABLE, sa.Column("report_validated_by", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f(FK), TABLE, "users", ["report_validated_by"], ["id"], ondelete="SET NULL"
    )
    op.create_index(op.f(INDEX), TABLE, ["report_validated_by"])


def downgrade() -> None:
    op.drop_index(op.f(INDEX), TABLE)
    op.drop_constraint(op.f(FK), TABLE)
    for name in ("report_validated_by", "report_validated_at", "expected_documents"):
        op.drop_column(TABLE, name)
    # PostgreSQL ne retire pas une valeur d'un type énuméré : elle reste, inutilisée.
    op.execute("UPDATE evidence SET kind = 'report' WHERE kind = 'study'")
