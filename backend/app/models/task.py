"""Tâches du projet (liste « À faire » de l'équipe) et commentaires.

- `ProjectTask` : une tâche libre que tout membre de l'équipe crée et confie à un collègue avec
  « @ », éventuellement rattachée à une activité du chronogramme.
- `Comment` : un commentaire posté sur une activité du chronogramme ou sur une tâche ; il est
  transmis par e-mail au responsable de l'activité ou de la tâche (et aux personnes citées).
"""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, TimestampMixin


class ProjectTask(IdMixin, TimestampMixin, Base):
    __tablename__ = "project_tasks"

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(500))
    # Personne à qui la tâche est confiée (citée avec « @ »).
    assignee_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    created_by_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    due_on: Mapped[date | None]
    # Activité du chronogramme à laquelle la tâche se rattache.
    activity_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("logframe_nodes.id", ondelete="SET NULL"), index=True
    )
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    done_by_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    # Résultat atteint, décrit par la personne qui termine la tâche (repris dans les rapports).
    result: Mapped[str] = mapped_column(Text, default="", server_default="")
    # Début du décompte du temps : moment où la tâche a été confiée à la personne (remis à jour
    # quand elle change de main).
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Heures de travail déclarées par la personne en terminant la tâche (timesheet mensuel).
    hours_spent: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    # Identifiant de l'envoi qui a terminé la tâche : un renvoi ne rejoint pas les pièces deux fois.
    completion_uuid: Mapped[UUID | None] = mapped_column(unique=True)


class TaskFile(IdMixin, TimestampMixin, Base):
    """Pièce justificative jointe à une tâche terminée (photo sans ses métadonnées, document,
    enregistrement)."""

    __tablename__ = "task_files"

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    task_id: Mapped[UUID] = mapped_column(
        ForeignKey("project_tasks.id", ondelete="CASCADE"), index=True
    )
    filename: Mapped[str] = mapped_column(String(300))
    content_type: Mapped[str] = mapped_column(String(120))
    size_bytes: Mapped[int]
    sha256: Mapped[str] = mapped_column(String(64))
    storage_key: Mapped[str] = mapped_column(String(300))
    is_photo: Mapped[bool] = mapped_column(default=False)
    # Les personnes visibles sur la photo ont accepté qu'elle figure dans les rapports.
    consent_given: Mapped[bool] = mapped_column(default=False)
    uploaded_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class Comment(IdMixin, TimestampMixin, Base):
    __tablename__ = "comments"
    __table_args__ = (
        CheckConstraint("(activity_id IS NULL) <> (task_id IS NULL)", name="one_target"),
    )

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    activity_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("logframe_nodes.id", ondelete="CASCADE"), index=True
    )
    task_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("project_tasks.id", ondelete="CASCADE"), index=True
    )
    author_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    body: Mapped[str] = mapped_column(Text)
    # Commentaire écrit sans réseau : un renvoi ne crée pas de doublon.
    client_uuid: Mapped[UUID | None] = mapped_column(unique=True)
