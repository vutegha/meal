"""temps passé sur les tâches et les activités (timesheet mensuel)

- project_tasks.assigned_at : moment où la tâche a été confiée à la personne (début du décompte),
  repris de created_at pour les tâches déjà confiées ;
- project_tasks.hours_spent et logframe_nodes.hours_spent : heures déclarées à la clôture ;
- logframe_nodes.actual_start : date de démarrage réel (passage à « en cours »).

Revision ID: 0056
Revises: 0055
Create Date: 2026-12-07 10:50:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0056"
down_revision: str | None = "0055"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "project_tasks", sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "project_tasks",
        sa.Column("hours_spent", sa.Numeric(precision=6, scale=2), nullable=True),
    )
    op.add_column("logframe_nodes", sa.Column("actual_start", sa.Date(), nullable=True))
    op.add_column(
        "logframe_nodes",
        sa.Column("hours_spent", sa.Numeric(precision=6, scale=2), nullable=True),
    )
    op.execute(
        "UPDATE project_tasks SET assigned_at = created_at "
        "WHERE assignee_id IS NOT NULL AND assigned_at IS NULL"
    )


def downgrade() -> None:
    op.drop_column("logframe_nodes", "hours_spent")
    op.drop_column("logframe_nodes", "actual_start")
    op.drop_column("project_tasks", "hours_spent")
    op.drop_column("project_tasks", "assigned_at")
