import re
from datetime import date, datetime
from decimal import Decimal
from typing import Literal, get_args
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models import EvidenceKind, ExecutionStatus
from app.models.execution import DEFAULT_DOCUMENTS, DocumentKey


class Participants(BaseModel):
    women: int = Field(default=0, ge=0)
    men: int = Field(default=0, ge=0)
    girls: int = Field(default=0, ge=0)
    boys: int = Field(default=0, ge=0)
    # Sous-ensemble des participants ci-dessus, pas une catégorie de plus.
    with_disability: int = Field(default=0, ge=0)

    @property
    def total(self) -> int:
        return self.women + self.men + self.girls + self.boys

    @model_validator(mode="after")
    def disability_within_total(self) -> "Participants":
        if self.with_disability > self.total:
            raise ValueError("Les personnes handicapées sont comptées parmi les participants")
        return self


# Services reconnus d'après l'adresse, pour l'icône et le libellé affichés.
_LINK_HOSTS: tuple[tuple[str, str], ...] = (
    ("drive.google.com", "google_drive"),
    ("docs.google.com", "google_drive"),
    ("photos.google.com", "google_photos"),
    ("photos.app.goo.gl", "google_photos"),
    ("onedrive.live.com", "onedrive"),
    ("1drv.ms", "onedrive"),
    ("sharepoint.com", "onedrive"),
    ("dropbox.com", "dropbox"),
    ("youtube.com", "youtube"),
    ("youtu.be", "youtube"),
    ("kobotoolbox.org", "kobo"),
)


_SCHEME = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:(?!\d)")


def link_kind(url: str) -> str:
    host = (urlsplit(url).hostname or "").lower()
    for domain, kind in _LINK_HOSTS:
        if host == domain or host.endswith("." + domain):
            return kind
    return "other"


class ExecutionLinkIn(BaseModel):
    """Lien vers une source de vérification hébergée ailleurs (http ou https seulement)."""

    url: str = Field(min_length=1, max_length=2000)
    label: str = Field(default="", max_length=300)

    @field_validator("url")
    @classmethod
    def web_address(cls, value: str) -> str:
        value = value.strip()
        # « drive.google.com/… » sans protocole : https ajouté. Un autre protocole
        # (javascript:, file:, mailto:…) est refusé, jamais complété.
        if not _SCHEME.match(value):
            value = f"https://{value.removeprefix('//')}"
        parts = urlsplit(value)
        if (
            parts.scheme.lower() not in ("http", "https")
            or "." not in (parts.hostname or "")
            or any(c.isspace() for c in value)
        ):
            raise ValueError("Adresse web invalide : elle doit commencer par https://")
        return value

    @field_validator("label")
    @classmethod
    def strip_label(cls, value: str) -> str:
        return value.strip()


class ExecutionLinkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    url: str
    label: str
    kind: str
    added_by: UUID | None
    created_at: datetime


# Dans l'ordre d'affichage.
DOCUMENT_KEYS: tuple[DocumentKey, ...] = get_args(DocumentKey)


def _ordered(keys: list[DocumentKey]) -> list[DocumentKey]:
    return [key for key in DOCUMENT_KEYS if key in keys]


class ExpectedDocumentOut(BaseModel):
    """Un document de la liste : attendu ou non, et où il en est."""

    key: DocumentKey
    expected: bool
    # missing (manque), to_validate (rapport d'activité transmis, à valider), done.
    state: Literal["missing", "to_validate", "done"]


class PendingDocumentsOut(BaseModel):
    """Activité réalisée dont il manque des documents, ou le rapport à valider."""

    # None : activité marquée terminée sans exécution saisie.
    execution_id: UUID | None
    activity_id: UUID
    label: str
    done_on: date | None
    responsible_id: UUID | None
    responsible_name: str
    missing: list[DocumentKey]
    to_validate: bool


class ReportValidationIn(BaseModel):
    validated: bool


class ExecutionIn(BaseModel):
    activity_id: UUID
    title: str = Field(default="", max_length=300)
    start_date: date
    end_date: date | None = None
    location: str = Field(default="", max_length=300)
    latitude: Decimal | None = Field(default=None, ge=-90, le=90)
    longitude: Decimal | None = Field(default=None, ge=-180, le=180)
    participants: Participants = Participants()
    notes: str = Field(default="", max_length=20_000)
    status: ExecutionStatus = ExecutionStatus.IN_PROGRESS
    client_uuid: UUID | None = None
    # Liens vers les sources de vérification gardées ailleurs (Google Drive, Photos…).
    links: list[ExecutionLinkIn] = Field(default_factory=list, max_length=20)
    # Absent (ancienne application) : liste par défaut.
    expected_documents: list[DocumentKey] = Field(default=list(DEFAULT_DOCUMENTS), max_length=20)

    @field_validator("expected_documents")
    @classmethod
    def documents_in_order(cls, value: list[DocumentKey]) -> list[DocumentKey]:
        return _ordered(value)

    @model_validator(mode="after")
    def dates_in_order(self) -> "ExecutionIn":
        if self.end_date and self.end_date < self.start_date:
            raise ValueError("La date de fin précède la date de début")
        return self


class ExecutionUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=300)
    start_date: date | None = None
    end_date: date | None = None
    location: str | None = Field(default=None, max_length=300)
    latitude: Decimal | None = Field(default=None, ge=-90, le=90)
    longitude: Decimal | None = Field(default=None, ge=-180, le=180)
    participants: Participants | None = None
    notes: str | None = Field(default=None, max_length=20_000)
    status: ExecutionStatus | None = None
    expected_documents: list[DocumentKey] | None = Field(default=None, max_length=20)

    @field_validator("expected_documents")
    @classmethod
    def documents_in_order(cls, value: list[DocumentKey] | None) -> list[DocumentKey]:
        if value is None:
            raise ValueError("Donnez la liste des documents attendus, même vide")
        return _ordered(value)


class NarrativeRequest(BaseModel):
    """Notes à mettre en forme, avec ce que la fiche d'exécution dit déjà."""

    notes: str = Field(min_length=1, max_length=20_000)
    start_date: date | None = None
    end_date: date | None = None
    location: str = Field(default="", max_length=300)
    participants: Participants = Participants()

    @field_validator("notes")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Écrivez ou dictez d'abord le déroulement")
        return value


class NarrativeDraft(BaseModel):
    """Rapport de déroulement proposé (sortie du modèle)."""

    content: str
    missing_information: list[str] = Field(default_factory=list)


# Façon dont le consentement des personnes photographiées ou enregistrées a été recueilli.
ConsentMethod = Literal["oral", "written", "guardian", "community"]


class EvidenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    execution_id: UUID
    kind: EvidenceKind
    filename: str
    content_type: str
    size_bytes: int
    caption: str
    taken_at: datetime | None
    latitude: Decimal | None
    longitude: Decimal | None
    consent_given: bool
    # oral, written, guardian (parent ou tuteur), community (accord collectif) ; vide : non précisé.
    consent_method: str = ""
    consent_recorded_at: datetime | None = None
    has_thumbnail: bool
    page_count: int
    # Visages détectés sur la photo ; floutés sur la vignette sauf décision contraire.
    faces: int = 0
    blur_faces: bool = True
    created_at: datetime


class EvidenceUpdate(BaseModel):
    kind: EvidenceKind | None = None
    caption: str | None = Field(default=None, max_length=2000)
    consent_given: bool | None = None
    consent_method: ConsentMethod | None = None
    blur_faces: bool | None = None


class ExecutionExpenseIn(BaseModel):
    budget_line_id: UUID
    amount: Decimal = Field(gt=0)
    spent_on: date
    reference: str = Field(default="", max_length=100)
    description: str = Field(default="", max_length=2000)
    currency: str = Field(default="", pattern="^([A-Z]{3})?$")
    exchange_rate: Decimal | None = Field(default=None, gt=0)


class ExecutionExpenseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    budget_line_id: UUID
    amount: Decimal
    spent_on: date
    reference: str
    description: str
    currency: str = ""
    original_amount: Decimal | None = None
    exchange_rate: Decimal | None = None


class ExecutionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    activity_id: UUID
    title: str
    start_date: date
    end_date: date | None
    location: str
    latitude: Decimal | None
    longitude: Decimal | None
    participants: Participants
    participants_total: int
    notes: str
    status: ExecutionStatus
    client_uuid: UUID | None
    evidence_count: int
    link_count: int = 0
    documents: list[ExpectedDocumentOut] = []
    spent: Decimal
    created_at: datetime


class ExecutionPage(BaseModel):
    """Une page de la liste des exécutions, la plus récente d'abord."""

    items: list[ExecutionOut]
    total: int
    limit: int
    offset: int


class ActivityRuns(BaseModel):
    """Bilan des exécutions d'une activité, calculé par la base (tableau de bord, chronogramme)."""

    activity_id: UUID
    count: int
    completed: int
    last_start_date: date
    # Mois où l'activité a été exécutée (premier jour du mois), pour le chronogramme.
    months: list[date]
    participants: Participants
    approved_reports: int


class ExecutionDetail(ExecutionOut):
    evidence: list[EvidenceOut]
    links: list[ExecutionLinkOut] = []
    expenses: list[ExecutionExpenseOut]
    planned: Decimal
    report_validated_at: datetime | None = None
    # La personne peut rédiger et valider le rapport : responsable de l'activité, ou
    # administrateur, chef de projet, chargé de suivi-évaluation.
    can_validate_report: bool = False


class UploadProgress(BaseModel):
    """Octets déjà reçus d'un envoi par morceaux."""

    received: int


ParticipantCategory = Literal["women", "men", "girls", "boys"]


class AttendanceItem(BaseModel):
    """Une ligne de la liste de présence : un code pseudonymisé, jamais le nom."""

    code: str = Field(min_length=1, max_length=40, pattern=r"^[A-Za-z0-9][A-Za-z0-9._/-]*$")
    category: ParticipantCategory
    with_disability: bool = False


class AttendanceIn(BaseModel):
    items: list[AttendanceItem] = Field(max_length=2000)
    # Remplacer les effectifs de l'exécution par ceux de la liste.
    update_counts: bool = True

    @model_validator(mode="after")
    def unique_codes(self) -> "AttendanceIn":
        seen: set[str] = set()
        for item in self.items:
            item.code = item.code.upper()
            if item.code in seen:
                raise ValueError(f"Le code {item.code} figure deux fois dans la liste")
            seen.add(item.code)
        return self


class AttendanceOut(BaseModel):
    items: list[AttendanceItem]
    participants: Participants
