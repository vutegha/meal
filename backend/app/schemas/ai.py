from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.i18n import LocalizedStr
from app.models import DocumentStatus, JobStatus, ProposalStatus

Level = Literal["goal", "outcome", "output", "activity", "sub_activity"]


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Sortie structurée demandée au modèle --------------------------------------
# Tous les champs sont obligatoires (éventuellement nuls) : c'est ce que les sorties
# structurées garantissent le mieux.


class MonthRange(BaseModel):
    start_month: int = Field(description="Premier mois de la période (1 = premier mois)")
    end_month: int = Field(description="Dernier mois de la période (inclus)")


class ExtractedNode(BaseModel):
    ref: str = Field(description="Identifiant unique dans cette réponse, ex. OS1, R1.2, A1.2.3")
    parent_ref: str | None = Field(description="ref du parent ; null pour l'objectif général")
    level: Level
    code: str = Field(description="Code tel qu'écrit dans le document, sinon le ref")
    title: str
    assumptions: str = Field(description="Hypothèses ou risques associés, sinon chaîne vide")
    start_month: int | None = Field(
        description="Activités : premier mois prévu au chronogramme, compté depuis le début du "
        "projet (1 = premier mois) ; null si le document ne le dit pas ou hors activités"
    )
    end_month: int | None = Field(
        description="Activités : dernier mois prévu au chronogramme (inclus), même convention"
    )
    month_ranges: list[MonthRange] = Field(
        default_factory=list,
        description="Activité répétée à des moments séparés (ex. mois 3, puis 10, puis 13) : "
        "chaque période séparée, dans l'ordre ; liste vide pour une activité d'un seul tenant",
    )
    source_document: int | None = Field(description="Numéro du document source (1, 2…)")
    source_page: int | None
    source_quote: str = Field(description="Extrait exact du document, 5 à 30 mots")


class ExtractedIndicator(BaseModel):
    node_ref: str
    code: str
    name: str
    unit: str
    baseline: float | None
    target: float | None
    aggregation: Literal["sum", "latest"]
    disaggregations: list[str]
    source_of_verification: str
    source_document: int | None
    source_page: int | None
    source_quote: str


class ExtractedBudgetLine(BaseModel):
    activity_ref: str | None = Field(
        description="ref de l'activité ; null pour les coûts de support"
    )
    donor_line_code: str
    label: str
    category: str
    quantity: float
    unit: str
    unit_cost: float
    frequency: float
    is_estimate: bool = Field(description="true si le montant n'est pas écrit dans le document")
    source_document: int | None
    source_page: int | None
    source_quote: str


class ExtractedProject(BaseModel):
    """Fiche du projet, pour compléter ce que l'utilisateur n'a pas saisi à la création."""

    donor: str = Field(description="Bailleur de fonds, sinon chaîne vide")
    start_date: str | None = Field(description="Date de début AAAA-MM-JJ si le document la donne")
    end_date: str | None = Field(description="Date de fin AAAA-MM-JJ si le document la donne")
    duration_months: int | None = Field(description="Durée du projet en mois")
    zones: list[str] = Field(description="Zones d'intervention (provinces, territoires…)")
    target_groups: list[str] = Field(description="Groupes cibles ou bénéficiaires")


class LogframeExtraction(BaseModel):
    summary: str = Field(description="Résumé du projet en 3 à 5 phrases")
    currency: str | None = Field(description="Code ISO de la devise du budget, ex. USD")
    project: ExtractedProject
    nodes: list[ExtractedNode]
    indicators: list[ExtractedIndicator]
    budget_lines: list[ExtractedBudgetLine]
    missing_information: list[str] = Field(
        description="Informations attendues dans un cadre logique mais absentes du document"
    )


# --- Proposition stockée (sortie du modèle + vérification des citations) -----------


class Verified(BaseModel):
    verified: bool = False


class ProposedNode(ExtractedNode, Verified):
    start_month: int | None = None
    end_month: int | None = None


class ProposedIndicator(ExtractedIndicator, Verified):
    pass


class ProposedBudgetLine(ExtractedBudgetLine, Verified):
    pass


class RetainedSelection(BaseModel):
    nodes: list[str] = []
    titles: dict[str, str] = {}
    indicators: list[int] = []
    budget_lines: list[int] = []


class LogframeProposal(BaseModel):
    summary: str
    currency: str | None
    # Absente des propositions faites avant le chronogramme.
    project: ExtractedProject | None = None
    documents: list[str] = []
    # Empreintes (sha256) des documents lus : relancer sur les mêmes documents est refusé.
    source_hashes: list[str] = []
    nodes: list[ProposedNode]
    indicators: list[ProposedIndicator]
    budget_lines: list[ProposedBudgetLine]
    missing_information: list[str]
    # Ce que l'équipe a retenu à l'enregistrement : le rapport reste consultable ensuite.
    retained: RetainedSelection | None = None


class ApplyNode(ExtractedNode):
    # Facultatifs ici : une proposition antérieure au chronogramme ne les contient pas.
    start_month: int | None = None
    end_month: int | None = None


class ApplyLogframeIn(BaseModel):
    """Sous-ensemble (éventuellement corrigé) de la proposition retenu par l'utilisateur."""

    nodes: list[ApplyNode]
    indicators: list[ExtractedIndicator] = []
    budget_lines: list[ExtractedBudgetLine] = []


# --- API ----------------------------------------------------------------------


class DocumentOut(ORMModel):
    id: UUID
    filename: str
    sha256: str
    kind: str
    size_bytes: int
    status: DocumentStatus
    page_count: int
    text_chars: int
    error: LocalizedStr
    created_at: datetime


class SearchHit(BaseModel):
    document_id: UUID
    filename: str
    page: int
    snippet: str
    rank: float
    # Trouvée par le sens (embeddings) sans partager les mots de la recherche.
    semantic: bool = False


class JobOut(ORMModel):
    id: UUID
    kind: str
    status: JobStatus
    result: dict[str, Any]
    error: LocalizedStr
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None
    # Durée habituelle de ce type de tâche dans l'organisation (médiane des dernières), pour
    # afficher une estimation pendant l'attente.
    expected_seconds: int | None = None


class ProposalOut(ORMModel):
    id: UUID
    kind: str
    status: ProposalStatus
    payload: dict[str, Any]
    created_at: datetime
    reviewed_at: datetime | None


class AiUsageRow(BaseModel):
    key: str
    label: str = ""
    calls: int
    errors: int
    cost_usd: Decimal
    input_tokens: int
    output_tokens: int


class AiCallOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
    purpose: str
    model: str
    status: str
    error: LocalizedStr
    cost_usd: Decimal
    duration_ms: int
    input_tokens: int
    output_tokens: int
    project_code: str | None = None


class AiUsage(BaseModel):
    month_cost_usd: Decimal
    monthly_budget_usd: Decimal | None
    calls_this_month: int
    # Mois en cours, par usage (extraction, TdR, rapports…) et par projet.
    by_purpose: list[AiUsageRow] = []
    by_project: list[AiUsageRow] = []
    # Six derniers mois, du plus ancien au plus récent (clé AAAA-MM).
    by_month: list[AiUsageRow] = []
    recent: list[AiCallOut] = []


# --- Traduction d'un document -------------------------------------------------------------


class TranslatedMeta(BaseModel):
    label: str
    value: str


class TranslatedSection(BaseModel):
    title: str
    content: str


class TranslatedDocument(BaseModel):
    title: str
    subtitle: str
    meta: list[TranslatedMeta]
    sections: list[TranslatedSection]


class TranslationIn(BaseModel):
    document: Literal["tor", "report", "periodic"]
    document_id: UUID
    target: Literal["fr", "en"]
