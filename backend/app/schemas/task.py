from datetime import date, datetime
from typing import Self
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


class PersonOut(BaseModel):
    """Personne que l'on peut citer avec « @ » dans le projet."""

    user_id: UUID
    full_name: str
    role: str


class TaskIn(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    assignee_id: UUID | None = None
    due_on: date | None = None
    activity_id: UUID | None = None


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=500)
    assignee_id: UUID | None = None
    due_on: date | None = None
    activity_id: UUID | None = None
    # Rouvrir (false). Terminer passe par POST …/complete, qui demande le résultat atteint ; ici,
    # true n'est admis que si le résultat est déjà décrit.
    done: bool | None = None
    result: str | None = Field(default=None, max_length=2000)
    # Heures de travail déclarées (timesheet) ; null les retire.
    hours_spent: float | None = Field(default=None, gt=0, le=999)


class TaskFileOut(BaseModel):
    id: UUID
    filename: str
    content_type: str
    size_bytes: int
    is_photo: bool
    consent_given: bool


class TaskOut(BaseModel):
    id: UUID
    project_id: UUID
    title: str
    assignee_id: UUID | None
    assignee_name: str | None
    created_by_id: UUID | None
    created_by_name: str | None
    due_on: date | None
    activity_id: UUID | None
    activity_label: str | None
    done_at: datetime | None
    done_by_name: str | None
    # Résultat atteint et pièces justificatives, saisis en terminant la tâche.
    result: str
    # Début du décompte (tâche confiée) et heures déclarées à la clôture (timesheet).
    assigned_at: datetime | None = None
    hours_spent: float | None = None
    files: list[TaskFileOut]
    created_at: datetime
    comments: int
    # La personne connectée peut modifier ou supprimer la tâche.
    can_edit: bool
    can_delete: bool


class MyTaskIn(BaseModel):
    """Tâche que la personne se donne depuis « Ma journée » : toujours rattachée à une activité
    d'un projet dont elle fait partie de l'équipe."""

    project_id: UUID
    activity_id: UUID
    title: str = Field(min_length=1, max_length=500)
    due_on: date | None = None


class MyTaskOut(TaskOut):
    project_code: str
    project_title: str


class ActivityChoice(BaseModel):
    id: UUID
    code: str
    title: str
    level: str
    planned_start: date | None
    planned_end: date | None
    status: str
    # La personne connectée est responsable de l'activité.
    mine: bool


class ProjectActivities(BaseModel):
    """Projet où la personne peut se donner une tâche, avec ses activités non terminées."""

    id: UUID
    code: str
    title: str
    activities: list[ActivityChoice]


class CommentIn(BaseModel):
    activity_id: UUID | None = None
    task_id: UUID | None = None
    body: str = Field(min_length=1, max_length=4000)
    # Personnes citées avec « @ » : elles reçoivent le commentaire elles aussi.
    mention_ids: list[UUID] = Field(default_factory=list, max_length=20)
    # Donné par l'application : renvoyer le même commentaire ne crée pas de doublon.
    client_uuid: UUID | None = None

    @model_validator(mode="after")
    def _one_target(self) -> Self:
        if (self.activity_id is None) == (self.task_id is None):
            raise ValueError("Indiquez une activité ou une tâche")
        if not self.body.strip():
            raise ValueError("Le commentaire est vide")
        return self


class CommentOut(BaseModel):
    id: UUID
    author_id: UUID | None
    author_name: str | None
    body: str
    created_at: datetime
    can_delete: bool
    # Nombre de personnes prévenues par e-mail (réponse à la publication seulement).
    notified: int = 0
