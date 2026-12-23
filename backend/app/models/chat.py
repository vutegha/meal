"""Discussion de groupe de l'organisation : une seule conversation, ouverte à tous ses membres.

- `ChatMessage` : un message. Il est effacé pour de bon par son auteur ou un administrateur, et
  chaque nuit passé la durée de conservation de l'espace (`chat_retention_months`).
- `ChatRead` : jusqu'où chaque membre a lu, pour compter ses messages non lus.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Index, Text, UniqueConstraint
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
