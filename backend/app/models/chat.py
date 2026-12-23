"""Discussion de groupe de l'organisation : une seule conversation, ouverte à tous ses membres.

- `ChatMessage` : un message. Il est effacé pour de bon par son auteur ou un administrateur, et
  chaque nuit passé la durée de conservation de l'espace (`chat_retention_months`).
- `ChatRead` : jusqu'où chaque membre a lu, pour compter ses messages non lus.
- `ChatReport` : message signalé aux administrateurs par un membre.
- `ChatBlock` : personne dont un membre ne veut plus voir les messages ; elle n'en sait rien.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, TimestampMixin


class ChatMessage(IdMixin, TimestampMixin, Base):
    __tablename__ = "chat_messages"
    # Derniers messages d'une organisation, lus toutes les quelques secondes.
    __table_args__ = (Index("ix_chat_messages_org_recent", "organization_id", "created_at"),)

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE")
    )
    author_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    body: Mapped[str] = mapped_column(Text)


class ChatRead(IdMixin, TimestampMixin, Base):
    __tablename__ = "chat_reads"
    __table_args__ = (UniqueConstraint("organization_id", "user_id"),)

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE")
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # Date du dernier message lu.
    last_read_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ChatReport(IdMixin, TimestampMixin, Base):
    __tablename__ = "chat_reports"
    __table_args__ = (UniqueConstraint("message_id", "reporter_id"),)

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    message_id: Mapped[UUID] = mapped_column(ForeignKey("chat_messages.id", ondelete="CASCADE"))
    reporter_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    # abuse, personal_data, spam ou other (app/schemas/chat.py).
    reason: Mapped[str] = mapped_column(String(20))


class ChatBlock(IdMixin, TimestampMixin, Base):
    __tablename__ = "chat_blocks"
    __table_args__ = (UniqueConstraint("organization_id", "user_id", "blocked_id"),)

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE")
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    blocked_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
