from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

FieldType = Literal[
    "text",
    "number",
    "integer",
    "select",
    "multiselect",
    "yesno",
    "date",
    "time",
    "geopoint",
    "note",
    "photo",
    "repeat",
]
ConditionOp = Literal["equals", "not_equals", "includes", "gt", "lt", "answered"]
ReviewStatus = Literal["pending", "validated", "rejected"]


class Condition(BaseModel):
    """Afficher une question seulement si une question précédente a telle réponse."""

    key: str = Field(pattern=r"^[a-z0-9_]{1,40}$")
    op: ConditionOp = "equals"
    value: str | float | bool | None = None


FormStatus = Literal["draft", "published", "closed"]
# Langues dans lesquelles une question peut être traduite (questionnaire multilingue).
FormLanguage = Literal["fr", "en", "sw", "ln", "pt"]


class FieldTranslation(BaseModel):
    """Une question dans une autre langue. Les réponses gardent les choix de la langue
    d'origine : la traduction ne change que ce qui est affiché à l'enquêteur."""

    label: str = Field(default="", max_length=300)
    hint: str = Field(default="", max_length=300)
    # Dans l'ordre des choix d'origine ; vide = choix d'origine affiché.
    options: list[str] = Field(default_factory=list, max_length=50)


class FormField(BaseModel):
    key: str = Field(pattern=r"^[a-z0-9_]{1,40}$")
    label: str = Field(min_length=1, max_length=300)
    type: FieldType
    required: bool = False
    options: list[str] = Field(default_factory=list, max_length=50)
    hint: str = Field(default="", max_length=300)
    # Donnée qui identifie une personne (nom, téléphone, numéro de carte) ou la concerne de près
    # (santé, statut) : absente de la synthèse et des exports, sauf demande explicite.
    personal: bool = False
    # Bornes : valeur pour un nombre, nombre de caractères pour un texte.
    min: float | None = None
    max: float | None = None
    # Toutes les conditions doivent être remplies pour que la question s'affiche.
    show_if: list[Condition] = Field(default_factory=list, max_length=5)
    # Groupe répété (membres du ménage, parcelles…) : ses questions, posées pour chaque entrée.
    # Les bornes min / max comptent alors les entrées.
    fields: list["FormField"] = Field(default_factory=list, max_length=30)
    # Libellé, aide et choix dans d'autres langues (swahili, lingala, portugais…).
    translations: dict[FormLanguage, FieldTranslation] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _options(self) -> "FormField":
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError(f"« {self.label} » : le minimum dépasse le maximum")
        if self.type == "repeat":
            if not self.fields:
                raise ValueError(f"« {self.label} » : au moins une question dans le groupe")
            if any(f.type == "repeat" for f in self.fields):
                raise ValueError(f"« {self.label} » : pas de groupe répété dans un groupe répété")
            _unique(self.fields)
            if self.min is not None and (self.min < 0 or not float(self.min).is_integer()):
                raise ValueError(f"« {self.label} » : nombre d'entrées entier attendu")
        else:
            self.fields = []
        if self.type not in ("number", "integer", "text", "repeat"):
            self.min = self.max = None
        if self.type == "note":
            self.required = False
            self.personal = False
        self.options = [o.strip() for o in self.options if o.strip()]
        if self.type in ("select", "multiselect"):
            if len(self.options) < 2:
                raise ValueError(f"« {self.label} » : au moins deux choix")
            if len(set(self.options)) != len(self.options):
                raise ValueError(f"« {self.label} » : choix en double")
        else:
            self.options = []
        self._clean_translations()
        return self

    def _clean_translations(self) -> None:
        cleaned: dict[FormLanguage, FieldTranslation] = {}
        for lang, item in self.translations.items():
            options = [o.strip()[:200] for o in item.options[: len(self.options)]]
            if not any(options):
                options = []
            else:
                options += [""] * (len(self.options) - len(options))
            label, hint = item.label.strip(), item.hint.strip()
            if label or hint or options:
                cleaned[lang] = FieldTranslation(label=label, hint=hint, options=options)
        self.translations = cleaned


def _unique(fields: list[FormField]) -> list[FormField]:
    keys = [f.key for f in fields]
    if len(set(keys)) != len(keys):
        raise ValueError("Deux questions ont la même clé")
    # Une condition porte sur une question posée avant (pas sur elle-même ni une note).
    earlier: dict[str, FormField] = {}
    for field in fields:
        for condition in field.show_if:
            if condition.key not in earlier or earlier[condition.key].type == "note":
                raise ValueError(
                    f"« {field.label} » : la condition doit porter sur une question précédente"
                )
        earlier[field.key] = field
    return fields


FormField.model_rebuild()


class DraftField(BaseModel):
    """Question proposée par l'IA, avant contrôle (la clé est calculée par le serveur)."""

    label: str
    type: FieldType
    required: bool
    options: list[str]
    hint: str
    personal: bool


class FormDraft(BaseModel):
    title: str
    description: str
    fields: list[DraftField]


class FormGenerateIn(BaseModel):
    request: str = Field(min_length=10, max_length=2000)
    activity_id: UUID | None = None


KoboUid = Field(default="", max_length=40, pattern=r"^[A-Za-z0-9]*$")


class FormIn(BaseModel):
    title: str = Field(min_length=3, max_length=300)
    description: str = Field(default="", max_length=4000)
    activity_id: UUID | None = None
    # Formulaire KoboToolbox d'origine, pour en récupérer les réponses.
    kobo_asset_uid: str = KoboUid
    fields: list[FormField] = Field(min_length=1, max_length=100)

    _unique = field_validator("fields")(_unique)


class FormUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=300)
    description: str | None = Field(default=None, max_length=4000)
    activity_id: UUID | None = None
    fields: list[FormField] | None = Field(default=None, min_length=1, max_length=100)
    status: FormStatus | None = None
    kobo_asset_uid: str | None = Field(default=None, max_length=40, pattern=r"^[A-Za-z0-9]*$")

    @field_validator("fields")
    @classmethod
    def _unique_fields(cls, fields: list[FormField] | None) -> list[FormField] | None:
        return None if fields is None else _unique(fields)


class FormOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    title: str
    description: str
    status: FormStatus
    fields: list[FormField]
    activity_id: UUID | None
    created_at: datetime
    submissions: int = 0
    version: int = 1
    kobo_asset_uid: str = ""
    kobo_pulled_at: datetime | None = None


class SubmissionIn(BaseModel):
    answers: dict[str, Any]
    location: str = Field(default="", max_length=300)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    collected_at: datetime | None = None
    client_uuid: UUID | None = None
    # Version du formulaire remplie hors ligne ; la version courante si absente.
    form_version: int | None = Field(default=None, ge=1)


class SubmissionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    form_id: UUID
    answers: dict[str, Any]
    form_version: int = 1
    location: str
    latitude: float | None
    longitude: float | None
    collected_at: datetime
    submitted_by: UUID | None
    submitter_name: str = ""
    review_status: ReviewStatus = "pending"
    review_comment: str = ""
    reviewed_at: datetime | None = None
    # Mêmes réponses qu'une autre réponse du formulaire : doublon probable, à vérifier.
    possible_duplicate: bool = False


class FormPhotoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    faces: int
    consent_given: bool
    has_thumbnail: bool = True


class SubmissionReview(BaseModel):
    status: ReviewStatus
    comment: str = Field(default="", max_length=1000)


class FieldSummary(BaseModel):
    key: str
    label: str
    type: FieldType
    answered: int
    personal: bool = False
    # Choix : effectif par option ; oui/non : effectif de chaque réponse.
    counts: dict[str, int] = Field(default_factory=dict)
    # Groupe répété : nombre total d'entrées.
    entries: int | None = None
    # Nombres : total, moyenne, minimum, maximum.
    total: float | None = None
    mean: float | None = None
    min: float | None = None
    max: float | None = None
    # Texte : quelques réponses récentes.
    samples: list[str] = Field(default_factory=list)


class FormSummary(BaseModel):
    submissions: int
    fields: list[FieldSummary]


class FormImport(BaseModel):
    """Formulaire converti (XLSForm ou KoboToolbox), à relire avant de l'enregistrer."""

    form: FormIn
    warnings: list[str] = Field(default_factory=list)


class KoboImportIn(BaseModel):
    asset_uid: str = Field(min_length=1, max_length=40, pattern=r"^[A-Za-z0-9]+$")


class KoboAsset(BaseModel):
    uid: str
    name: str
    deployed: bool
    submissions: int


class KoboPullOut(BaseModel):
    added: int
    already: int
    rejected: int
    errors: list[str] = Field(default_factory=list)
    pulled_at: datetime


class KoboSettingsOut(BaseModel):
    server: str = ""
    token_set: bool = False


class KoboSettingsIn(BaseModel):
    server: str = Field(min_length=8, max_length=200)
    token: str = Field(min_length=10, max_length=200)
