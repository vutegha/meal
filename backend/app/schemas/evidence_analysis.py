"""Documents de preuve lus par Trasséo pour proposer la saisie d'une exécution."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

EntryField = Literal[
    "title",
    "start_date",
    "end_date",
    "location",
    "women",
    "men",
    "girls",
    "boys",
    "with_disability",
    "notes",
]
DocumentKind = Literal["report", "study", "minutes", "attendance", "photo", "other"]


class Sourced(BaseModel):
    """D'où vient une proposition : document, page et passage cité."""

    source_document: int | None = None
    source_page: int | None = None
    source_quote: str = ""


# --- Sortie du modèle --------------------------------------------------------------


class ReadDocument(BaseModel):
    document: int
    kind: DocumentKind
    caption: str = ""


class ReadField(Sourced):
    field: EntryField
    value: str


class ReadCategory(BaseModel):
    dimension: str
    category: str
    value: float


class ReadIndicator(Sourced):
    indicator_ref: str
    value: float | None = None
    numerator: float | None = None
    denominator: float | None = None
    breakdown: list[ReadCategory] = Field(default_factory=list)
    period_start: str = ""
    period_end: str = ""
    comment: str = ""


class EvidenceReading(BaseModel):
    summary: str
    documents: list[ReadDocument] = Field(default_factory=list)
    fields: list[ReadField] = Field(default_factory=list)
    indicators: list[ReadIndicator] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


# --- Proposition contrôlée par le serveur ------------------------------------------


class Checked(Sourced):
    # Le passage cité figure bien dans le texte du document. Toujours faux pour une page lue en
    # image (scan, photo) : `scanned` le dit, la personne vérifie elle-même.
    verified: bool = False
    scanned: bool = False


class ProposedDocument(BaseModel):
    filename: str
    kind: DocumentKind
    caption: str = ""


class ProposedField(Checked):
    field: EntryField
    value: str


class RecordedValue(BaseModel):
    period_start: str
    period_end: str
    value: str


class ProposedValue(Checked):
    indicator_id: UUID
    code: str
    name: str
    unit: str
    aggregation: str
    value: str
    numerator: str | None = None
    denominator: str | None = None
    breakdown: dict[str, dict[str, str]] = Field(default_factory=dict)
    period_start: str = ""
    period_end: str = ""
    comment: str = ""
    # Valeurs déjà saisies sur la même période : un doublon fausserait le cumul.
    recorded: list[RecordedValue] = Field(default_factory=list)


class EvidenceProposal(BaseModel):
    """Résultat de la tâche « evidence_analysis », dans l'ordre des fichiers envoyés."""

    summary: str
    documents: list[ProposedDocument]
    fields: list[ProposedField]
    indicators: list[ProposedValue]
    warnings: list[str]
