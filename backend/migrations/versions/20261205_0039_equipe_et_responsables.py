"""équipe de projet, responsable et avancement des activités

Chaque activité reçoit un responsable, un état (à faire, en cours, terminé) et une date de fin
réelle ; chaque projet une équipe (sous Row Level Security). Les activités déjà exécutées dont la
fin prévue est passée sont marquées terminées, pour ne pas relancer d'anciens projets.

Revision ID: 0039
Revises: 0038
Create Date: 2026-12-05 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from app.core import rls

revision: str = "0039"
down_revision: str | None = "0038"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

task_status = sa.Enum("todo", "in_progress", "done", name="task_status")


def upgrade() -> None:
    task_status.create(op.get_bind(), checkfirst=True)
    op.add_column("logframe_nodes", sa.Column("responsible_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_logframe_nodes_responsible_id_users"),
        "logframe_nodes",
        "users",
        ["responsible_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(op.f("ix_logframe_nodes_responsible_id"), "logframe_nodes", ["responsible_id"])
    op.add_column(
        "logframe_nodes",
        sa.Column("status", task_status, server_default="todo", nullable=False),
    )
    op.add_column("logframe_nodes", sa.Column("actual_end", sa.Date(), nullable=True))
    op.execute(
        """
        UPDATE logframe_nodes n SET status = 'done', actual_end = n.planned_end
        WHERE n.planned_end < current_date
          AND EXISTS (SELECT 1 FROM activity_executions e WHERE e.activity_id = n.id)
        """
    )
    op.execute(
        """
        UPDATE logframe_nodes n SET status = 'in_progress'
        WHERE n.status = 'todo'
          AND EXISTS (SELECT 1 FROM activity_executions e WHERE e.activity_id = n.id)
        """
    )

    op.create_table(
        "project_members",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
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
            name=op.f("fk_project_members_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_project_members_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_project_members_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_project_members")),
        sa.UniqueConstraint("project_id", "user_id", name=op.f("uq_project_members_project_id")),
    )
    for column in ("organization_id", "project_id", "user_id"):
        op.create_index(op.f(f"ix_project_members_{column}"), "project_members", [column])
    for statement in rls.enable_statements("project_members"):
        op.execute(statement)


def downgrade() -> None:
    for statement in rls.disable_statements("project_members"):
        op.execute(statement)
    op.drop_table("project_members")
    op.drop_column("logframe_nodes", "actual_end")
    op.drop_column("logframe_nodes", "status")
    op.drop_index(op.f("ix_logframe_nodes_responsible_id"), table_name="logframe_nodes")
    op.drop_constraint(
        op.f("fk_logframe_nodes_responsible_id_users"), "logframe_nodes", type_="foreignkey"
    )
    op.drop_column("logframe_nodes", "responsible_id")
    task_status.drop(op.get_bind(), checkfirst=True)
