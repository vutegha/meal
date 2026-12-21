"""Durée réaliste d'une activité, d'après son type et son budget.

Un atelier ou une formation dure quelques jours, pas des mois ; une enquête quelques semaines ;
des travaux plusieurs mois. Trasséo le déduit, dans cet ordre :

1. du budget de l'activité : une ligne comptée en jours, semaines ou mois (« Location de salle,
   5 jours », « Per diem participants » en personne/jour × 5) ou un libellé qui le dit
   (« Per diem (3 jours) ») donne la durée ; c'est le repère le plus sûr, l'équipe l'a chiffré ;
2. sinon du type d'activité reconnu dans son intitulé (français ou anglais), avec une fourchette
   habituelle ;
3. plusieurs sessions (« 6 ateliers communautaires », ligne « sessions × 4 ») allongent la durée :
   une session par quinzaine.

Aucun type reconnu et aucun budget en temps : pas de durée attendue (la règle générale du
chronogramme s'applique).
"""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from app.models import BudgetLine


@dataclass(frozen=True)
class ActivityType:
    key: str
    words: tuple[str, ...]
    min_days: int
    typical_days: int
    max_days: int


# Du plus précis au plus général : « atelier de formation » est une formation.
TYPES: tuple[ActivityType, ...] = (
    ActivityType(
        "training",
        ("formation", "former ", "forme ", "renforcement des capacites", "training", "train "),
        2,
        5,
        10,
    ),
    ActivityType(
        "workshop",
        (
            "atelier",
            "seminaire",
            "conference",
            "restitution",
            "lancement",
            "reunion",
            "rencontre",
            "workshop",
            "seminar",
            "meeting",
            "launch",
        ),
        1,
        3,
        5,
    ),
    ActivityType(
        "survey",
        (
            "enquete",
            "etude",
            "collecte",
            "evaluation",
            "diagnostic",
            "cartographie",
            "recensement",
            "survey",
            "study",
            "assessment",
            "baseline",
            "mapping",
        ),
        10,
        30,
        60,
    ),
    ActivityType(
        "distribution",
        ("distribu", "remise", "dotation", "octroi", "transfert monetaire", "cash transfer"),
        1,
        14,
        30,
    ),
    ActivityType(
        "procurement",
        ("achat", "acquisition", "acquerir", "passation", "recrut", "procure", "purchase"),
        14,
        30,
        60,
    ),
    ActivityType(
        "awareness",
        ("sensibilis", "campagne", "plaidoyer", "awareness", "campaign", "advocacy"),
        7,
        30,
        90,
    ),
    ActivityType(
        "works",
        (
            "construction",
            "construire",
            "rehabilit",
            "forage",
            "amenage",
            "installation",
            "build",
            "rehabilitat",
            "drill",
        ),
        30,
        90,
        180,
    ),
)

# Unités de temps d'une ligne de budget, en jours.
TIME_UNITS = (
    (("semaine", "week", "sem"), 7),
    (("mois", "month", "mensuel"), 30),
    (("jour", "journee", "day", "nuit", "nuitee", "night", "j"), 1),
)
PERSON_WORDS = ("personne", "pers", "participant", "pax", "person", "agent", "/")
SESSION_WORDS = ("session", "seance", "atelier", "formation", "workshop", "training", "cycle")
DURATION_IN_TEXT = re.compile(
    r"(\d+)\s*(jours?|j\b|days?|semaines?|weeks?|mois|months?)", re.IGNORECASE
)
SESSIONS_IN_TITLE = re.compile(
    r"(\d+)\s+(ateliers|formations|sessions|seances|reunions|rencontres|workshops|trainings"
    r"|meetings|campagnes|distributions|enquetes)"
)
# Écart entre deux sessions d'une même activité.
SESSION_GAP_DAYS = 14
MAX_SESSIONS = 24


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return f" {text} "


def activity_type(title: str) -> ActivityType | None:
    text = normalize(title)
    return next((t for t in TYPES if any(w in text for w in t.words)), None)


def _time_factor(text: str) -> int | None:
    words = set(re.findall(r"[a-z]+", text))
    for names, days in TIME_UNITS:
        if any(n in words or (len(n) > 3 and n in text) for n in names):
            return days
    return None


def _line_days(line: BudgetLine) -> int | None:
    """Durée qu'une ligne de budget donne à son activité, en jours, ou None."""
    label = normalize(line.label)
    found = DURATION_IN_TEXT.search(label)
    if found:
        return int(found.group(1)) * (_time_factor(found.group(2)) or 1)
    unit = normalize(line.unit)
    factor = _time_factor(unit)
    if factor is None:
        return None
    quantity, frequency = Decimal(line.quantity or 0), Decimal(line.frequency or 1)
    # « personne/jour » × fréquence : la fréquence compte les jours ; sinon la quantité
    # (« 5 jours » de salle), ou la fréquence quand la quantité vaut 1.
    per_person = any(w in unit for w in PERSON_WORDS)
    count = frequency if per_person or quantity <= 1 else quantity
    days = int(count) * factor
    return days if days > 0 else None


def _line_sessions(line: BudgetLine) -> int:
    text = normalize(f"{line.label} {line.unit}")
    if not any(w in text for w in SESSION_WORDS) or _line_days(line) is not None:
        return 1
    unit = normalize(line.unit)
    count = line.quantity if any(w in unit for w in SESSION_WORDS) else line.frequency
    return max(1, min(MAX_SESSIONS, int(Decimal(count or 1))))


def expected_duration(title: str, lines: Iterable[BudgetLine]) -> dict[str, Any] | None:
    """Durée attendue d'une activité : {days, min_days, max_days, source, type, line, sessions},
    ou None quand rien ne permet de la déduire."""
    lines = list(lines)
    kind = activity_type(title)
    found = SESSIONS_IN_TITLE.search(normalize(title))
    sessions = max([int(found.group(1)) if found else 1, *(_line_sessions(line) for line in lines)])
    sessions = max(1, min(MAX_SESSIONS, sessions))
    budget = [(days, line) for line in lines if (days := _line_days(line))]
    if budget:
        days, line = max(budget, key=lambda pair: pair[0])
        return {
            "days": days,
            "min_days": days,
            # Préparation et suivi autour des jours budgétés.
            "max_days": max(days * 3, days + 14),
            "source": "budget",
            "type": kind.key if kind else "",
            "line": line.label[:120],
            "sessions": 1,
        }
    if kind is None:
        return None
    spread = (sessions - 1) * SESSION_GAP_DAYS
    return {
        "days": sessions * kind.typical_days + spread,
        "min_days": sessions * kind.min_days,
        "max_days": 2 * (sessions * kind.max_days + spread),
        "source": "type",
        "type": kind.key,
        "line": "",
        "sessions": sessions,
        "type_min": kind.min_days,
        "type_max": kind.max_days,
    }


# --- Activités répétées -------------------------------------------------------------------

# Rythme écrit dans l'intitulé : tous les N mois.
RHYTHMS: tuple[tuple[tuple[str, ...], int], ...] = (
    (("bimestriel", "tous les deux mois", "bimonthly"), 2),
    (("trimestriel", "chaque trimestre", "par trimestre", "quarterly", "each quarter"), 3),
    (("semestriel", "chaque semestre", "par semestre", "semi-annual", "biannual", "biannuel"), 6),
    (("mensuel", "chaque mois", "par mois", "monthly", "each month"), 1),
    (("annuel", "chaque annee", "par an ", "par annee", "yearly", "annual", "each year"), 12),
)
TIMES_IN_TITLE = re.compile(
    r"(\d+|deux|trois|quatre|cinq|six|two|three|four|five|six)\s+"
    r"(fois|editions|passages|vagues|rounds|times|cycles)\b"
)
NUMBER_WORDS = {
    "deux": 2,
    "trois": 3,
    "quatre": 4,
    "cinq": 5,
    "six": 6,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
}
# Unité d'une ligne de budget comptée par occurrence de l'activité.
OCCURRENCE_UNITS = ("trimestre", "semestre", "edition", "fois", "passage", "vague", "round")
MAX_OCCURRENCES = 24


def _count(word: str) -> int:
    return NUMBER_WORDS.get(word) or int(word)


def repetition(
    title: str, lines: Iterable[BudgetLine], window_months: int
) -> dict[str, Any] | None:
    """Activité qui revient à des moments séparés (trimestrielle, « 3 fois », ligne de budget
    comptée par trimestre ou par édition) : {count, every_months, source, line}, ou None."""
    text = normalize(title)
    every = next((m for words, m in RHYTHMS if any(w in text for w in words)), None)
    times = TIMES_IN_TITLE.search(text)
    sessions = SESSIONS_IN_TITLE.search(text)
    count, source, line_label = 0, "title", ""
    if times:
        count = _count(times.group(1))
    elif every:
        # « 4 ateliers trimestriels » : quatre occurrences ; sinon une par période du projet.
        count = int(sessions.group(1)) if sessions else max(1, window_months // every)
    else:
        for line in lines:
            unit = normalize(line.unit)
            if any(u in unit for u in OCCURRENCE_UNITS):
                quantity, frequency = Decimal(line.quantity or 0), Decimal(line.frequency or 1)
                found = int(frequency if frequency > 1 else quantity)
                if found > count:
                    count, source, line_label = found, "budget", line.label[:120]
    count = min(MAX_OCCURRENCES, count)
    if count < 2:
        return None
    return {"count": count, "every_months": every, "source": source, "line": line_label}


def occurrence_duration(title: str, lines: Iterable[BudgetLine], count: int) -> dict[str, Any]:
    """Durée attendue de chaque occurrence d'une activité répétée."""
    lines = list(lines)
    kind = activity_type(title)
    budget = [days for line in lines if (days := _line_days(line))]
    if kind is not None:
        days, low, high = kind.typical_days, kind.min_days, kind.max_days * 2
        source = "type"
    elif budget:
        days = max(1, max(budget) // count)
        low, high, source = days, max(days * 3, days + 14), "budget"
    else:
        days, low, high, source = 7, 1, 31, "default"
    return {
        "days": days,
        "min_days": low,
        "max_days": high,
        "source": source,
        "type": kind.key if kind else "",
        "line": "",
        "sessions": 1,
    }
