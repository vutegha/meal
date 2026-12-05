from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.i18n import LocalizedStr
from app.models import TorStatus


class TorSection(BaseModel):
    key: str = Field(max_length=60)
    title: str = Field(max_length=200)
    content: str = Field(default="", max_length=50_000)


# --- Sortie structurée demandée au modèle ------------------------------------------


class DraftSection(BaseModel):
    key: str = Field(description="Clé de la section, telle que donnée dans la demande")
    content: str = Field(description="Contenu de la section en Markdown simple")


class TorDraft(BaseModel):
    title: str = Field(description="Titre des TdR, ex. « TdR : formation des membres des AVEC »")
    sections: list[DraftSection]
    missing_information: list[str] = Field(
        description="Informations nécessaires aux TdR mais absentes des sources"
    )


class SectionElaboration(BaseModel):
    content: str = Field(description="Section entière, approfondie, en Markdown simple")
    missing_information: list[str] = Field(
        description="Informations nécessaires à la section mais absentes des sources"
    )


# --- API ------------------------------------------------------------------------


class TorUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    sections: list[TorSection]
    # Sections reprises telles que Trasséo les a approfondies (« Élaborer plus ») : ce ne sont
    # pas des améliorations de l'équipe, Trasséo ne les apprend pas.
    from_traceo: list[str] = Field(default_factory=list, max_length=30)


class ElaborateIn(BaseModel):
    section_key: str = Field(min_length=1, max_length=60)
    instructions: str = Field(
        default="", max_length=2000, description="Ce que la personne veut voir approfondi"
    )


class TorReview(BaseModel):
    comment: str = Field(default="", max_length=5000)


class TorSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    activity_id: UUID
    title: str
    status: TorStatus
    version: int
    updated_at: datetime


class TorOut(TorSummary):
    project_id: UUID
    template_id: UUID | None = None
    sections: list[TorSection]
    missing_information: list[str]
    review_comment: str
    submitted_at: datetime | None
    approved_at: datetime | None
    created_at: datetime


class TorVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    version: int
    title: str
    note: LocalizedStr
    created_by: UUID | None
    created_at: datetime


class GenerateTorIn(BaseModel):
    instructions: str = Field(
        default="", max_length=2000, description="Précisions de l'utilisateur pour la rédaction"
    )
    template_id: UUID | None = Field(
        default=None, description="Modèle à suivre ; sinon celui du bailleur ou de l'organisation"
    )


# --- Apprentissage : ce que Trasséo retient pour les prochains TdR -------------------

KnowledgeKind = Literal["edit", "approved", "reference", "note"]
KnowledgeUse = Literal["context", "model"]


class KnowledgeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    kind: KnowledgeKind
    use_as: KnowledgeUse
    title: str
    section_key: str
    donor: str
    active: bool
    validated: bool
    preview: str
    chars: int
    used_count: int
    last_used_at: datetime | None
    source_tor_id: UUID | None
    source_project_id: UUID | None
    template_id: UUID | None
    created_at: datetime
    updated_at: datetime


class KnowledgeDetail(KnowledgeOut):
    before: str
    content: str


class KnowledgeList(BaseModel):
    learning: bool = Field(description="Trasséo retient les améliorations et les TdR approuvés")
    items: list[KnowledgeOut]


class NoteIn(BaseModel):
    content: str = Field(min_length=3, max_length=2000)
    donor: str = Field(default="", max_length=200)


class KnowledgeUpdate(BaseModel):
    active: bool | None = None
    title: str | None = Field(default=None, min_length=1, max_length=300)
    content: str | None = Field(default=None, min_length=3, max_length=50_000)
    donor: str | None = Field(default=None, max_length=200)
    use_as: KnowledgeUse | None = None


class LearningIn(BaseModel):
    enabled: bool


class ImportedTemplate(BaseModel):
    id: UUID
    name: str
    sections: int
    is_default: bool


class UploadOut(BaseModel):
    item: KnowledgeOut
    template: ImportedTemplate | None = None
    # Pourquoi aucun modèle de sections n'a été créé pour un document importé comme modèle :
    # « no_sections » (aucune section repérée) ou « plan » (modèles hors de la formule).
    template_note: Literal["", "no_sections", "plan"] = ""
