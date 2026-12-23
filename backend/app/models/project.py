import enum
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import (
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    false,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, IdMixin, TimestampMixin


def _enum(cls: type[enum.Enum], name: str) -> Enum:
    return Enum(cls, name=name, values_callable=lambda e: [m.value for m in e])


class ProjectStatus(enum.StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    CLOSED = "closed"


class NodeLevel(enum.StrEnum):
    GOAL = "goal"
    OUTCOME = "outcome"
    OUTPUT = "output"
    ACTIVITY = "activity"
    SUB_ACTIVITY = "sub_activity"


# Niveau parent attendu pour chaque niveau du cadre logique.
PARENT_LEVEL: dict[NodeLevel, NodeLevel | None] = {
    NodeLevel.GOAL: None,
    NodeLevel.OUTCOME: NodeLevel.GOAL,
    NodeLevel.OUTPUT: NodeLevel.OUTCOME,
    NodeLevel.ACTIVITY: NodeLevel.OUTPUT,
    NodeLevel.SUB_ACTIVITY: NodeLevel.ACTIVITY,
}


class TaskStatus(enum.StrEnum):
    """Avancement d'une activité, tenu par son responsable."""

    TODO = "todo"
    IN_PROGRESS = "in_progress"
    DONE = "done"


class Aggregation(enum.StrEnum):
    SUM = "sum"
    LATEST = "latest"
    # Moyenne des valeurs saisies (score moyen, revenu moyen par enquête).
    MEAN = "mean"
    # Pourcentage calculé : somme des numérateurs / somme des dénominateurs × 100.
    PERCENT = "percent"


class Project(IdMixin, TimestampMixin, Base):
    __tablename__ = "projects"
    __table_args__ = (UniqueConstraint("organization_id", "code"),)

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    code: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default="")
    donor: Mapped[str] = mapped_column(String(200), default="")
    start_date: Mapped[date | None]
    end_date: Mapped[date | None]
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    language: Mapped[str] = mapped_column(String(8), default="fr")
    status: Mapped[ProjectStatus] = mapped_column(
        _enum(ProjectStatus, "project_status"), default=ProjectStatus.DRAFT
    )
    zones: Mapped[list[str]] = mapped_column(JSONB, default=list)
    target_groups: Mapped[list[str]] = mapped_column(JSONB, default=list)
    # Échéances de rapportage au bailleur : [{kind, period_start, period_end, due_date, label}].
    reporting_schedule: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default="[]"
    )
    # Taux de change vers la devise du projet : [{currency, rate, valid_from}].
    exchange_rates: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    # Trasséo désigne seul un responsable aux activités qui n'en ont pas, 14 jours avant leur début.
    auto_assign: Mapped[bool] = mapped_column(default=False, server_default=false())
    # Chronogramme validé : Trasséo propose alors le plan de suivi-évaluation (models/meal_plan).
    schedule_validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    schedule_validated_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    # Projet archivé : rien n'est effacé, il passe en lecture seule et sort des listes, des
    # rappels et de « Ma journée ». Un projet ne se supprime jamais (règle de Serge, 2026-12-05).
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LogframeNode(IdMixin, TimestampMixin, Base):
    __tablename__ = "logframe_nodes"

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    parent_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("logframe_nodes.id", ondelete="CASCADE"), index=True
    )
    level: Mapped[NodeLevel] = mapped_column(_enum(NodeLevel, "node_level"))
    code: Mapped[str] = mapped_column(String(40), default="")
    title: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text, default="")
    assumptions: Mapped[str] = mapped_column(Text, default="")
    position: Mapped[int] = mapped_column(default=0)
    # Période prévue au chronogramme (activités et sous-activités).
    planned_start: Mapped[date | None]
    planned_end: Mapped[date | None]
    # Activité répétée (ex. mars, octobre puis janvier) : ses périodes {"start", "end"} triées.
    # planned_start/planned_end couvrent alors de la première à la dernière. Vide : une période.
    periods: Mapped[list[dict[str, str]] | None] = mapped_column(JSONB)
    # Membre qui porte l'activité : reçoit ses rappels (à venir, en retard).
    responsible_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    status: Mapped[TaskStatus] = mapped_column(
        _enum(TaskStatus, "task_status"), default=TaskStatus.TODO, server_default="todo"
    )
    # Date de fin réelle, posée quand l'activité passe à « terminé ».
    actual_end: Mapped[date | None]
    # Date de démarrage réel, posée quand l'activité passe à « en cours » (timesheet).
    actual_start: Mapped[date | None]
    # Heures de travail déclarées par le responsable en terminant l'activité.
    hours_spent: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))


class ProjectLogo(IdMixin, TimestampMixin, Base):
    """Logo du bailleur ou d'un partenaire technique et financier du projet, repris en tête des
    documents produits pour le projet (timesheet). Image réencodée en PNG, sans métadonnées."""

    __tablename__ = "project_logos"

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(200))
    # « donor » (bailleur) ou « partner » (partenaire technique et financier).
    kind: Mapped[str] = mapped_column(String(20), default="partner")
    position: Mapped[int] = mapped_column(default=0)
    image: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)


class ProjectShareLink(IdMixin, TimestampMixin, Base):
    """Lien de consultation d'un projet pour un bailleur ou un partenaire, sans compte : ITT,
    rapports approuvés et, si coché, budget. Seule l'empreinte du jeton est gardée ; le lien
    expire et peut être révoqué. Chaque consultation est inscrite au journal."""

    __tablename__ = "project_share_links"

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    label: Mapped[str] = mapped_column(String(200))
    show_budget: Mapped[bool] = mapped_column(default=False)
    show_reports: Mapped[bool] = mapped_column(default=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    last_viewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    view_count: Mapped[int] = mapped_column(default=0)


class ProjectMember(IdMixin, TimestampMixin, Base):
    """Équipe d'un projet : les membres de l'organisation qui y travaillent. Sans équipe
    définie, tous les membres comptent."""

    __tablename__ = "project_members"
    __table_args__ = (UniqueConstraint("project_id", "user_id"),)

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)


class BudgetLine(IdMixin, TimestampMixin, Base):
    __tablename__ = "budget_lines"

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    # Nul pour les coûts de support non rattachés à une activité.
    activity_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("logframe_nodes.id", ondelete="SET NULL"), index=True
    )
    label: Mapped[str] = mapped_column(String(300))
    category: Mapped[str] = mapped_column(String(100), default="")
    donor_line_code: Mapped[str] = mapped_column(String(40), default="")
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    unit: Mapped[str] = mapped_column(String(40), default="")
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    frequency: Mapped[Decimal] = mapped_column(Numeric(18, 4), default=Decimal(1))
    is_estimate: Mapped[bool] = mapped_column(default=False)

    expenses: Mapped[list["Expense"]] = relationship(
        back_populates="budget_line", cascade="all, delete-orphan"
    )

    @property
    def planned(self) -> Decimal:
        return (self.quantity * self.unit_cost * self.frequency).quantize(Decimal("0.01"))


class Expense(IdMixin, TimestampMixin, Base):
    __tablename__ = "expenses"

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    budget_line_id: Mapped[UUID] = mapped_column(
        ForeignKey("budget_lines.id", ondelete="CASCADE"), index=True
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    spent_on: Mapped[date]
    reference: Mapped[str] = mapped_column(String(100), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    # Dépense payée dans une autre devise : `amount` est converti dans la devise du projet.
    currency: Mapped[str] = mapped_column(String(3), default="")
    original_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    exchange_rate: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    # Dépense réelle rattachée à une exécution d'activité (étape 5), sinon nulle.
    execution_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("activity_executions.id", ondelete="SET NULL"), index=True
    )

    budget_line: Mapped[BudgetLine] = relationship(back_populates="expenses")


class Indicator(IdMixin, TimestampMixin, Base):
    __tablename__ = "indicators"

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    node_id: Mapped[UUID] = mapped_column(
        ForeignKey("logframe_nodes.id", ondelete="CASCADE"), index=True
    )
    code: Mapped[str] = mapped_column(String(40), default="")
    name: Mapped[str] = mapped_column(Text)
    definition: Mapped[str] = mapped_column(Text, default="")
    unit: Mapped[str] = mapped_column(String(40), default="")
    baseline: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    target: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    aggregation: Mapped[Aggregation] = mapped_column(
        _enum(Aggregation, "aggregation"), default=Aggregation.SUM
    )
    disaggregations: Mapped[list[str]] = mapped_column(JSONB, default=list)
    source_of_verification: Mapped[str] = mapped_column(Text, default="")
    collection_method: Mapped[str] = mapped_column(Text, default="")
    frequency: Mapped[str] = mapped_column(String(40), default="")
    # Cibles intermédiaires : [{period_start, period_end, target}].
    period_targets: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    # Calcul de la valeur depuis un formulaire : voir schemas.project.FormRule.
    form_rule: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    # Indicateur commun de l'organisation (même code dans plusieurs projets) : additionné au
    # niveau du portefeuille dans le tableau de bord de l'organisation.
    common_code: Mapped[str] = mapped_column(String(40), default="", server_default="", index=True)
    # Sens attendu : « increase » (hausse) ou « decrease » (baisse, ex. taux de malnutrition).
    direction: Mapped[str] = mapped_column(
        String(10), default="increase", server_default="increase"
    )
    # Fiche de référence (PIRS) : formule, justification de la cible, limites, référence.
    calculation: Mapped[str] = mapped_column(Text, default="", server_default="")
    target_justification: Mapped[str] = mapped_column(Text, default="", server_default="")
    limitations: Mapped[str] = mapped_column(Text, default="", server_default="")
    baseline_date: Mapped[date | None] = mapped_column(Date)
    baseline_source: Mapped[str] = mapped_column(Text, default="", server_default="")
    owner_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )

    values: Mapped[list["IndicatorValue"]] = relationship(
        back_populates="indicator",
        cascade="all, delete-orphan",
        order_by="IndicatorValue.period_end",
    )


class IndicatorValue(IdMixin, TimestampMixin, Base):
    __tablename__ = "indicator_values"
    # Avancement des indicateurs : seules les valeurs totales (sans désagrégation) comptent.
    __table_args__ = (
        Index(
            "ix_indicator_values_totals",
            "indicator_id",
            "period_end",
            postgresql_where=text("disaggregation = '{}'::jsonb"),
        ),
    )

    organization_id: Mapped[UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    indicator_id: Mapped[UUID] = mapped_column(
        ForeignKey("indicators.id", ondelete="CASCADE"), index=True
    )
    period_start: Mapped[date]
    period_end: Mapped[date]
    value: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    # Indicateur en pourcentage : numérateur et dénominateur de la valeur totale.
    numerator: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    denominator: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    disaggregation: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    source: Mapped[str] = mapped_column(Text, default="")
    recorded_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    # Exécution d'activité dont provient la valeur (étape 6), pour la traçabilité.
    execution_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("activity_executions.id", ondelete="SET NULL"), index=True
    )
    # Saisie de l'application mobile (ligne du total) : un renvoi ne crée pas de doublon.
    client_uuid: Mapped[UUID | None] = mapped_column(unique=True)

    indicator: Mapped[Indicator] = relationship(back_populates="values")
