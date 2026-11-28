"""module rédaction de projets : brouillons, sections et versions

Module autonome (ADR 0004) : ses tables ne référencent aucune table MEAL.

Revision ID: 0028
Revises: 0027
Create Date: 2026-11-28 14:09:47.378915
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.core import rls

TABLES = ("drafts", "draft_sections", "draft_section_versions")
ENUMS = ("draft_section_state", "draft_status", "draft_kind")

revision: str = "0028"
down_revision: str | None = "0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "drafts",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("kind", sa.Enum("concept_note", "proposal", name="draft_kind"), nullable=False),
        sa.Column(
            "status", sa.Enum("in_progress", "archived", name="draft_status"), nullable=False
        ),
        sa.Column("language", sa.String(length=8), nullable=False),
        sa.Column("donor", sa.String(length=200), nullable=False),
        sa.Column("call_reference", sa.String(length=300), nullable=False),
        sa.Column("zones", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("target_groups", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("budget_indicative", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("duration_months", sa.Integer(), nullable=True),
        sa.Column("idea", sa.Text(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_drafts_created_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_drafts_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_drafts")),
    )
    op.create_index(op.f("ix_drafts_created_by"), "drafts", ["created_by"], unique=False)
    op.create_index(op.f("ix_drafts_organization_id"), "drafts", ["organization_id"], unique=False)
    op.create_table(
        "draft_sections",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("draft_id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.String(length=60), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("guidance", sa.Text(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column(
            "state",
            sa.Enum("to_write", "proposed", "validated", name="draft_section_state"),
            nullable=False,
        ),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("proposal", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["draft_id"],
            ["drafts.id"],
            name=op.f("fk_draft_sections_draft_id_drafts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_draft_sections_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_draft_sections")),
        sa.UniqueConstraint("draft_id", "key", name=op.f("uq_draft_sections_draft_id")),
    )
    op.create_index(
        op.f("ix_draft_sections_draft_id"), "draft_sections", ["draft_id"], unique=False
    )
    op.create_index(
        op.f("ix_draft_sections_organization_id"),
        "draft_sections",
        ["organization_id"],
        unique=False,
    )
    op.create_table(
        "draft_section_versions",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("section_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("origin", sa.String(length=20), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_draft_section_versions_created_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_draft_section_versions_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["section_id"],
            ["draft_sections.id"],
            name=op.f("fk_draft_section_versions_section_id_draft_sections"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_draft_section_versions")),
        sa.UniqueConstraint(
            "section_id", "version", name=op.f("uq_draft_section_versions_section_id")
        ),
    )
    op.create_index(
        op.f("ix_draft_section_versions_created_by"),
        "draft_section_versions",
        ["created_by"],
        unique=False,
    )
    op.create_index(
        op.f("ix_draft_section_versions_organization_id"),
        "draft_section_versions",
        ["organization_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_draft_section_versions_section_id"),
        "draft_section_versions",
        ["section_id"],
        unique=False,
    )
    for table in TABLES:
        for statement in rls.enable_statements(table):
            op.execute(statement)


def downgrade() -> None:
    op.drop_index(op.f("ix_draft_section_versions_section_id"), table_name="draft_section_versions")
    op.drop_index(
        op.f("ix_draft_section_versions_organization_id"), table_name="draft_section_versions"
    )
    op.drop_index(op.f("ix_draft_section_versions_created_by"), table_name="draft_section_versions")
    op.drop_table("draft_section_versions")
    op.drop_index(op.f("ix_draft_sections_organization_id"), table_name="draft_sections")
    op.drop_index(op.f("ix_draft_sections_draft_id"), table_name="draft_sections")
    op.drop_table("draft_sections")
    op.drop_index(op.f("ix_drafts_organization_id"), table_name="drafts")
    op.drop_index(op.f("ix_drafts_created_by"), table_name="drafts")
    op.drop_table("drafts")
    for name in ENUMS:
        sa.Enum(name=name).drop(op.get_bind(), checkfirst=True)
