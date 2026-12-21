"""Liens externes vers les sources de vérification d'une exécution (Google Drive, Photos…).

Revision ID: 0073
Revises: 0072
Create Date: 2026-12-21 18:40:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from app.core import rls

revision: str = "0073"
down_revision: str | None = "0072"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "execution_links",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("execution_id", sa.Uuid(), nullable=False),
        sa.Column("url", sa.String(length=2000), nullable=False),
        sa.Column("label", sa.String(length=300), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("added_by", sa.Uuid(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["added_by"],
            ["users.id"],
            name=op.f("fk_execution_links_added_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["execution_id"],
            ["activity_executions.id"],
            name=op.f("fk_execution_links_execution_id_activity_executions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_execution_links_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_execution_links_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_execution_links")),
    )
    for column in ("added_by", "execution_id", "organization_id", "project_id"):
        op.create_index(
            op.f(f"ix_execution_links_{column}"), "execution_links", [column], unique=False
        )
    for statement in rls.enable_statements("execution_links"):
        op.execute(statement)


def downgrade() -> None:
    for column in ("added_by", "execution_id", "organization_id", "project_id"):
        op.drop_index(op.f(f"ix_execution_links_{column}"), table_name="execution_links")
    op.drop_table("execution_links")
