from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

Language = Literal["fr", "en"]
SectionStatus = Literal["todo", "proposed", "validated"]
VersionOrigin = Literal["ai", "user"]
VersionState = Literal["proposed", "accepted", "rejected", "superseded"]


class DraftIn(BaseModel):
    title: str = Field(min_length=2, max_length=300)
    # Bailleur visé ; vide s'il n'est pas encore connu.
    donor: str = Field(max_length=200)
    language: Language
    # Note de cadrage : l'idée, le problème, la zone, la durée, le budget indicatif.
    brief: str = Field(max_length=20000)


class DraftVersionOut(BaseModel):
    id: UUID
    number: int
    origin: VersionOrigin
    state: VersionState
    content: str
    # Consigne donnée à l'IA pour cette version.
    instructions: str
    # Faits que l'IA n'a pas pu appuyer sur le cadrage, et questions qu'elle pose.
    to_verify: list[str]
    questions: list[str]
    created_by: UUID | None
    created_at: datetime


class DraftSectionOut(BaseModel):
    id: UUID
    position: int
    key: str
    title: str
    guidance: str
    status: SectionStatus
    # Texte validé ; vide tant qu'aucune version n'a été acceptée.
    content: str
    # Version en attente de validation, s'il y en a une.
    proposal: DraftVersionOut | None
    updated_at: datetime


class DraftSummary(BaseModel):
    id: UUID
    title: str
    donor: str
    language: Language
    sections: int
    validated: int
    proposed: int
    created_at: datetime
    updated_at: datetime


class DraftOut(BaseModel):
    id: UUID
    title: str
    donor: str
    language: Language
    brief: str
    created_by: UUID | None
    created_at: datetime
    updated_at: datetime
    sections: list[DraftSectionOut]


class DraftGenerateIn(BaseModel):
    # Précisions pour cette rédaction ; vide pour une première version sans consigne.
    instructions: str = Field(max_length=2000)


class DraftProposalIn(BaseModel):
    content: str = Field(min_length=1, max_length=100000)


# --- Sortie structurée demandée au modèle --------------------------------------


class SectionText(BaseModel):
    """Une section rédigée par l'IA, avec ce qu'elle n'a pas pu établir."""

    content: str = Field(description="Texte de la section, en Markdown simple, sans son titre")
    to_verify: list[str] = Field(
        description="Faits écrits dans le texte que la note de cadrage ne permet pas d'établir"
    )
    questions: list[str] = Field(
        description="Questions à poser à l'organisation pour compléter cette section"
    )
