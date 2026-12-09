"""Valeur d'un indicateur calculée depuis un formulaire de collecte (règle `Indicator.form_rule`).

Rien n'est enregistré ici : la valeur est proposée à la personne qui saisit, avec sa
ventilation et le nombre de réponses, puis enregistrée comme une saisie ordinaire.
"""

from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.i18n import tr
from app.models import CollectionForm, FormSubmission, Indicator, Project
from app.schemas.form import Condition, FormField
from app.schemas.project import FormProposal, FormRule
from app.services.forms import visible


def _invalid(message: str) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, message)


async def check_rule(
    session: AsyncSession, project: Project, indicator_dimensions: list[str], rule: FormRule
) -> CollectionForm:
    """Le formulaire est du projet et les questions citées existent, du bon type."""
    form = await session.scalar(
        select(CollectionForm).where(
            CollectionForm.id == rule.form_id, CollectionForm.project_id == project.id
        )
    )
    if form is None:
        raise _invalid("Formulaire introuvable dans ce projet")
    fields = {f["key"]: FormField.model_validate(f) for f in form.fields}
    if rule.field and (
        rule.field not in fields or fields[rule.field].type not in ("number", "integer")
    ):
        raise _invalid("La question à additionner doit être un nombre du formulaire")
    for condition in rule.where:
        if condition.key not in fields:
            raise _invalid("La condition porte sur une question inconnue du formulaire")
    if rule.split_by:
        if rule.split_by not in fields or fields[rule.split_by].type not in (
            "select",
            "yesno",
        ):
            raise _invalid("La ventilation se fait par une question à choix unique ou oui/non")
        if rule.dimension not in indicator_dimensions:
            raise _invalid("Cette ventilation n'est pas prévue pour l'indicateur")
    return form


def _tidy(value: Decimal) -> Decimal:
    """45.0 → 45 : les réponses en nombre arrivent en flottants."""
    return value.quantize(Decimal(1)) if value == value.to_integral_value() else value


def _amount(rule: FormRule, answers: dict[str, Any]) -> Decimal | None:
    if rule.mode == "count":
        return Decimal(1)
    raw = answers.get(rule.field or "")
    if raw is None:
        return None
    try:
        return Decimal(str(raw))
    except InvalidOperation:
        return None


async def propose(
    session: AsyncSession, project: Project, indicator: Indicator, start: date, end: date
) -> FormProposal:
    if not indicator.form_rule:
        raise _invalid("Aucun calcul depuis un formulaire n'est défini pour cet indicateur")
    rule = FormRule.model_validate(indicator.form_rule)
    form = await check_rule(session, project, indicator.disaggregations, rule)
    statuses = ["validated"] if rule.only_validated else ["validated", "pending"]
    rows = await session.scalars(
        select(FormSubmission).where(
            FormSubmission.form_id == form.id,
            FormSubmission.review_status.in_(statuses),
            func.date(FormSubmission.collected_at) >= start,
            func.date(FormSubmission.collected_at) <= end,
        )
    )
    fields = {f["key"]: FormField.model_validate(f) for f in form.fields}
    probe = FormField(key="probe", label="probe", type="text", show_if=[])
    filters = [Condition(key=c.key, op=c.op, value=c.value) for c in rule.where]
    total = Decimal(0)
    split: dict[str, Decimal] = {}
    counted = pending = 0
    for submission in rows:
        answers = submission.answers or {}
        if filters and not visible(probe.model_copy(update={"show_if": filters}), answers):
            continue
        amount = _amount(rule, answers)
        if amount is None:
            continue
        counted += 1
        pending += submission.review_status == "pending"
        total += amount
        if rule.split_by:
            raw = answers.get(rule.split_by)
            # Une réponse sans la question de ventilation reste comptée : la somme fait le total.
            if raw is None:
                label = tr("Non renseigné", project.language)
            elif fields[rule.split_by].type == "yesno":
                label = tr("Oui" if raw else "Non", project.language)
            else:
                label = str(raw)
            split[label] = split.get(label, Decimal(0)) + amount
    total = _tidy(total)
    split = {label: _tidy(amount) for label, amount in split.items()}
    breakdown = {rule.dimension: split} if rule.dimension and split else {}
    source = tr(
        "Formulaire « {title} » : {count} réponse(s) du {start} au {end}",
        project.language,
        title=form.title,
        count=counted,
        start=start.strftime("%d/%m/%Y"),
        end=end.strftime("%d/%m/%Y"),
    )
    return FormProposal(
        form_id=form.id,
        form_title=form.title,
        value=total,
        breakdown=breakdown,
        submissions=counted,
        pending=pending,
        source=source,
    )
