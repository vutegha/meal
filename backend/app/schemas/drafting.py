"""Module Rédaction de projets : schémas de l'API et sortie structurée du modèle."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models import DraftKind, DraftStatus, SectionState

# --- Sortie structurée demandée au modèle --------------------------------------


class SectionProposal(BaseModel):
    content: str = Field(description="Texte proposé pour la section, en Markdown simple")
    to_verify: list[str] = Field(
        description="Faits ou chiffres à vérifier ou à fournir, repérés [à vérifier : …]"
    )
    questions: list[str] = Field(description="Au plus trois questions à poser à l'équipe")


# --- API ------------------------------------------------------------------------


def _clean_list(values: list[str]) -> list[str]:
    return [v.strip() for v in values if v.strip()]


class DraftIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    kind: DraftKind = DraftKind.PROPOSAL
    language: str = Field(default="fr", pattern=r"^(fr|en)$")
    donor: str = Field(default="", max_length=200)
    call_reference: str = Field(default="", max_length=300)
    zones: list[str] = Field(default_factory=list, max_length=30)
    target_groups: list[str] = Field(default_factory=list, max_length=30)
    budget_indicative: Decimal | None = Field(default=None, ge=0)
    currency: str = Field(default="USD", pattern=r"^[A-Z]{3}$")
    duration_months: int | None = Field(default=None, ge=1, le=120)
    idea: str = Field(default="", max_length=10_000)

    _lists = field_validator("zones", "target_groups")(_clean_list)


class DraftUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    status: DraftStatus | None = None
    donor: str | None = Field(default=None, max_length=200)
    call_reference: str | None = Field(default=None, max_length=300)
    zones: list[str] | None = Field(default=None, max_length=30)
    target_groups: list[str] | None = Field(default=None, max_length=30)
    budget_indicative: Decimal | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    duration_months: int | None = Field(default=None, ge=1, le=120)
    idea: str | None = Field(default=None, max_length=10_000)


class SectionProposalOut(BaseModel):
    content: str
    to_verify: list[str]
    questions: list[str]
    instructions: str = ""
    # « ai » : proposée par l'IA ; « human » : écrite par un membre qui ne valide pas lui-même.
    origin: str = "ai"
    created_at: datetime | None = None


class DraftSectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    key: str
    title: str
    guidance: str
    position: int
    state: SectionState
    content: str
    proposal: SectionProposalOut | None
    version: int
    updated_at: datetime


class DraftSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    kind: DraftKind
    status: DraftStatus
    donor: str
    language: str
    created_at: datetime
    updated_at: datetime


class DraftOut(DraftSummary):
    call_reference: str
    zones: list[str]
    target_groups: list[str]
    budget_indicative: Decimal | None
    currency: str
    duration_months: int | None
    idea: str
    sections: list[DraftSectionOut]
    # Faux quand l'option n'est plus active : brouillon consultable en lecture seule.
    editable: bool = True


class WriteSectionIn(BaseModel):
    instructions: str = Field(default="", max_length=2000)


class AcceptSectionIn(BaseModel):
    # Texte retouché avant acceptation ; absent : la proposition telle quelle.
    content: str | None = Field(default=None, max_length=50_000)


class SectionContentIn(BaseModel):
    content: str = Field(max_length=50_000)


class SectionVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    version: int
    content: str
    origin: str
    created_at: datetime
