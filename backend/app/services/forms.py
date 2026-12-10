"""Contrôle des réponses aux formulaires de collecte et synthèse par question."""

import re
from datetime import date
from typing import Any
from uuid import UUID

from app.models import FormSubmission
from app.schemas.form import Condition, FieldSummary, FormField, FormSummary

MAX_TEXT = 4000


class InvalidAnswers(ValueError):
    pass


TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def _bounds(field: FormField, measure: float, text: bool = False) -> None:
    label = field.label
    if field.min is not None and measure < field.min:
        if text:
            raise InvalidAnswers(f"« {label} » : au moins {field.min:g} caractères")
        raise InvalidAnswers(f"« {label} » : valeur minimale {field.min:g}")
    if field.max is not None and measure > field.max:
        if text:
            raise InvalidAnswers(f"« {label} » : au plus {field.max:g} caractères")
        raise InvalidAnswers(f"« {label} » : valeur maximale {field.max:g}")


def _bounds_entries(field: FormField, count: int) -> None:
    if field.min is not None and count < field.min:
        raise InvalidAnswers(f"« {field.label} » : au moins {field.min:g} entrées")
    if field.max is not None and count > field.max:
        raise InvalidAnswers(f"« {field.label} » : au plus {field.max:g} entrées")


def photo_ids(fields: list[FormField], answers: dict[str, Any]) -> list[UUID]:
    """Photos citées par des réponses déjà contrôlées, y compris dans les groupes répétés."""
    found: list[UUID] = []
    for field in fields:
        value = answers.get(field.key)
        if value is None:
            continue
        if field.type == "photo":
            found.append(UUID(value["photo_id"]))
        elif field.type == "repeat":
            for entry in value:
                found.extend(photo_ids(field.fields, entry))
    return found


def _clean(field: FormField, value: Any) -> Any:
    """Valeur normalisée, ou exception avec un message lisible par la personne qui saisit."""
    label = field.label
    if field.type == "text":
        text = str(value).strip()
        if len(text) > MAX_TEXT:
            raise InvalidAnswers(f"« {label} » : réponse trop longue")
        if text:
            _bounds(field, len(text), text=True)
        return text or None
    if field.type in ("number", "integer"):
        try:
            number = float(str(value).replace(",", "."))
        except ValueError:
            raise InvalidAnswers(f"« {label} » : un nombre est attendu") from None
        _bounds(field, number)
        if field.type == "integer":
            if not number.is_integer():
                raise InvalidAnswers(f"« {label} » : un nombre entier est attendu")
            return int(number)
        return number
    if field.type == "time":
        text = str(value).strip()[:5]
        if not TIME.match(text):
            raise InvalidAnswers(f"« {label} » : heure attendue (HH:MM)")
        return text
    if field.type == "geopoint":
        try:
            lat, lon = float(value["latitude"]), float(value["longitude"])
        except (TypeError, KeyError, ValueError):
            raise InvalidAnswers(f"« {label} » : position attendue") from None
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise InvalidAnswers(f"« {label} » : position hors limites")
        return {"latitude": round(lat, 6), "longitude": round(lon, 6)}
    if field.type == "photo":
        try:
            photo = UUID(str(value["photo_id"]))
        except (TypeError, KeyError, ValueError):
            raise InvalidAnswers(f"« {label} » : photo attendue") from None
        return {"photo_id": str(photo)}
    if field.type == "repeat":
        if not isinstance(value, list) or not all(isinstance(v, dict) for v in value):
            raise InvalidAnswers(f"« {label} » : liste d'entrées attendue")
        _bounds_entries(field, len(value))
        entries = []
        for number, entry in enumerate(value, start=1):
            try:
                entries.append(validate_answers(field.fields, entry))
            except InvalidAnswers as exc:
                raise InvalidAnswers(f"« {label} » n° {number} : {exc}") from None
        return entries or None
    if field.type == "yesno":
        if isinstance(value, bool):
            return value
        raise InvalidAnswers(f"« {label} » : oui ou non attendu")
    if field.type == "date":
        try:
            return date.fromisoformat(str(value)).isoformat()
        except ValueError:
            raise InvalidAnswers(f"« {label} » : date attendue (AAAA-MM-JJ)") from None
    if field.type == "select":
        if value not in field.options:
            raise InvalidAnswers(f"« {label} » : choix inconnu")
        return value
    values = value if isinstance(value, list) else [value]
    if any(v not in field.options for v in values):
        raise InvalidAnswers(f"« {label} » : choix inconnu")
    return [o for o in field.options if o in values] or None


def _holds(condition: Condition, answer: Any) -> bool:
    """Condition d'affichage évaluée sur la réponse (déjà contrôlée) d'une question précédente."""
    if condition.op == "answered":
        return answer is not None
    if answer is None:
        return condition.op == "not_equals"
    if condition.op == "includes":
        return isinstance(answer, list) and condition.value in answer
    if condition.op in ("gt", "lt"):
        try:
            left, right = float(answer), float(condition.value)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            return False
        return left > right if condition.op == "gt" else left < right
    same = answer == condition.value or (isinstance(answer, list) and [condition.value] == answer)
    return same if condition.op == "equals" else not same


def visible(field: FormField, answers: dict[str, Any]) -> bool:
    return all(_holds(c, answers.get(c.key)) for c in field.show_if)


def validate_answers(fields: list[FormField], answers: dict[str, Any]) -> dict[str, Any]:
    """Réponses contrôlées. Une question masquée par sa condition n'est ni exigée ni gardée."""
    known = {f.key for f in fields}
    unknown = set(answers) - known
    if unknown:
        raise InvalidAnswers(f"Questions inconnues : {', '.join(sorted(unknown))}")
    clean: dict[str, Any] = {}
    for field in fields:
        if field.type == "note" or not visible(field, clean):
            continue
        raw = answers.get(field.key)
        value = None if raw is None or raw == "" or raw == [] else _clean(field, raw)
        if value is None:
            if field.required:
                raise InvalidAnswers(f"« {field.label} » : réponse obligatoire")
            continue
        clean[field.key] = value
    return clean


def summarize(fields: list[FormField], submissions: list[FormSubmission]) -> FormSummary:
    summaries = []
    for field in fields:
        if field.type == "note":
            continue
        values = [s.answers[field.key] for s in submissions if field.key in s.answers]
        summary = FieldSummary(
            key=field.key,
            label=field.label,
            type=field.type,
            answered=len(values),
            personal=field.personal,
        )
        if field.personal and field.type not in ("select", "multiselect", "yesno"):
            # Ni réponses citées, ni minimum ou maximum qui désigneraient une personne.
            summaries.append(summary)
            continue
        if field.type in ("select", "multiselect"):
            summary.counts = {o: 0 for o in field.options}
            for value in values:
                for option in value if isinstance(value, list) else [value]:
                    if option in summary.counts:
                        summary.counts[option] += 1
        elif field.type == "yesno":
            summary.counts = {
                "yes": sum(1 for v in values if v),
                "no": sum(1 for v in values if not v),
            }
        elif field.type in ("number", "integer") and values:
            numbers = [float(v) for v in values]
            summary.total = sum(numbers)
            summary.mean = round(summary.total / len(numbers), 2)
            summary.min, summary.max = min(numbers), max(numbers)
        elif field.type == "repeat":
            summary.entries = sum(len(v) for v in values)
        elif field.type in ("text", "time"):
            summary.samples = [str(v) for v in values[-5:]][::-1]
        summaries.append(summary)
    return FormSummary(submissions=len(submissions), fields=summaries)
