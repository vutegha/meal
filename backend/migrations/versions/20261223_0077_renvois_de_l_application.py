"""Renvois de l'application mobile reconnus : commentaires, valeurs, tâches terminées

Revision ID: 0077
Revises: 0076
Create Date: 2026-12-23 20:40:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0077"
down_revision: str | None = "0076"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

COLUMNS = (
    ("comments", "client_uuid"),
    ("indicator_values", "client_uuid"),
    ("project_tasks", "completion_uuid"),
)


def upgrade() -> None:
    for table, column in COLUMNS:
        op.add_column(table, sa.Column(column, sa.Uuid(), nullable=True))
        op.create_unique_constraint(op.f(f"uq_{table}_{column}"), table, [column])


def downgrade() -> None:
    for table, column in reversed(COLUMNS):
        op.drop_constraint(op.f(f"uq_{table}_{column}"), table, type_="unique")
        op.drop_column(table, column)
