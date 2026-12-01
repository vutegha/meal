"""WhatsApp canal de messagerie par défaut

- Numéro des échanges SMS et WhatsApp chiffré en base, retrouvé par son empreinte
  (`phone_index`), comme le contact des retours (0026). Les numéros existants sont chiffrés ici.
- Statut de remise annoncé par Meta (remis, lu) et modèle de message utilisé.
- Accord WhatsApp de la personne à l'origine d'un retour.
- Téléphone (chiffré) et accord pour les alertes sur WhatsApp ou par SMS des utilisateurs.
- Canal par lequel une alerte est partie.
- Réglages de la plateforme modifiables dans le back-office.

Revision ID: 0034
Revises: 0033
Create Date: 2026-12-01 16:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.core.crypto import decrypt_field, encrypt_field, phone_index

revision: str = "0034"
down_revision: str | None = "0033"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

messages = sa.table(
    "sms_messages",
    sa.column("id", sa.Uuid),
    sa.column("phone", sa.Text),
    sa.column("phone_index", sa.String),
)


def upgrade() -> None:
    op.drop_index(op.f("ix_sms_messages_phone"), table_name="sms_messages")
    op.alter_column("sms_messages", "phone", type_=sa.Text(), existing_type=sa.String(32))
    op.add_column(
        "sms_messages",
        sa.Column("phone_index", sa.String(length=40), nullable=False, server_default=""),
    )
    op.alter_column("sms_messages", "phone_index", server_default=None)
    op.create_index(
        op.f("ix_sms_messages_phone_index"), "sms_messages", ["phone_index"], unique=False
    )
    op.add_column(
        "sms_messages",
        sa.Column("template", sa.String(length=100), server_default="", nullable=False),
    )
    op.add_column("sms_messages", sa.Column("status_at", sa.DateTime(timezone=True), nullable=True))
    # Migration avec le propriétaire des tables : la Row Level Security ne filtre rien ici.
    bind = op.get_bind()
    for row in bind.execute(sa.select(messages.c.id, messages.c.phone)).all():
        plain = decrypt_field(row.phone or "")
        bind.execute(
            messages.update()
            .where(messages.c.id == row.id)
            .values(phone=encrypt_field(plain), phone_index=phone_index(plain))
        )

    op.add_column(
        "feedback_entries",
        sa.Column("whatsapp_consent", sa.String(length=10), server_default="", nullable=False),
    )
    op.add_column(
        "feedback_entries",
        sa.Column("whatsapp_consent_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column("users", sa.Column("phone", sa.Text(), server_default="", nullable=False))
    op.add_column(
        "users",
        sa.Column("phone_alerts", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column(
        "users", sa.Column("phone_alerts_consent_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "notifications",
        sa.Column("sent_channel", sa.String(length=20), server_default="", nullable=False),
    )
    op.create_table(
        "platform_settings",
        sa.Column("key", sa.String(length=50), nullable=False),
        sa.Column(
            "value",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("key"),
    )


def downgrade() -> None:
    op.drop_table("platform_settings")
    op.drop_column("notifications", "sent_channel")
    op.drop_column("users", "phone_alerts_consent_at")
    op.drop_column("users", "phone_alerts")
    op.drop_column("users", "phone")
    op.drop_column("feedback_entries", "whatsapp_consent_at")
    op.drop_column("feedback_entries", "whatsapp_consent")
    bind = op.get_bind()
    for row in bind.execute(sa.select(messages.c.id, messages.c.phone)).all():
        bind.execute(
            messages.update()
            .where(messages.c.id == row.id)
            .values(phone=decrypt_field(row.phone or "")[:32])
        )
    op.drop_column("sms_messages", "status_at")
    op.drop_column("sms_messages", "template")
    op.drop_index(op.f("ix_sms_messages_phone_index"), table_name="sms_messages")
    op.drop_column("sms_messages", "phone_index")
    op.alter_column("sms_messages", "phone", type_=sa.String(32), existing_type=sa.Text())
    op.create_index(op.f("ix_sms_messages_phone"), "sms_messages", ["phone"], unique=False)
