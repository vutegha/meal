"""Import d'un formulaire XLSForm (fichier Excel ODK / KoboToolbox) ou du contenu d'un
formulaire KoboToolbox, qui a la même structure (feuilles « survey » et « choices »).

Rien n'est enregistré : le formulaire converti s'ouvre dans l'éditeur, avec la liste de ce
qui n'a pas pu être repris (groupes aplatis, calculs, photos, conditions trop complexes).
"""

import io
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any, cast

from openpyxl import load_workbook
from pydantic import ValidationError

from app.schemas.form import Condition, FieldTranslation, FormField, FormIn, FormLanguage
from app.services.form_generation import field_key

MAX_FIELDS = 100
MAX_BYTES = 5 * 1024 * 1024

TYPES = {
    "text": "text",
    "string": "text",
    "integer": "integer",
    "int": "integer",
    "decimal": "number",
    "range": "number",
    "date": "date",
    "time": "time",
    "geopoint": "geopoint",
    "note": "note",
    "acknowledge": "yesno",
}
# Métadonnées remplies par l'appareil : rien à demander à l'enquêteur.
SILENT = {
    "start",
    "end",
    "today",
    "deviceid",
    "subscriberid",
    "simserial",
    "phonenumber",
    "username",
    "email",
    "audit",
    "start-geopoint",
    "background-audio",
    "hidden",
    "calculate",
}
GROUPS = {"begin_group", "begin group"}
REPEATS = {"begin_repeat", "begin repeat"}
MEDIA = {"audio", "video", "file", "barcode", "signature"}
PHOTOS = {"image", "photo"}
YES = {"yes", "true", "1", "oui", "true()"}
LABEL_LANGS = ("french", "français", "francais", "fr")
# Colonnes « label::Langue » reprises comme traductions de la question.
LANG_CODES = {
    "fr": ("french", "français", "francais", "fr"),
    "en": ("english", "anglais", "en"),
    "sw": ("swahili", "kiswahili", "sw"),
    "ln": ("lingala", "ln"),
    "pt": ("portuguese", "português", "portugues", "portugais", "pt"),
}

_REF = r"\$\{([A-Za-z0-9_\-.]+)\}"
_VAL = r"(?:'([^']*)'|\"([^\"]*)\"|(-?\d+(?:\.\d+)?))"
_COMPARE = re.compile(rf"^{_REF}\s*(=|!=|>=|<=|>|<)\s*{_VAL}$")
_SELECTED = re.compile(rf"^selected\(\s*{_REF}\s*,\s*{_VAL}\s*\)$")
_BOUND = re.compile(r"^\.\s*(>=|<=|>|<)\s*(-?\d+(?:\.\d+)?)$")
_LENGTH = re.compile(r"^string-length\(\s*\.\s*\)\s*(<=|<|>=|>)\s*(\d+)$")


class XlsFormError(ValueError):
    pass


@dataclass
class Imported:
    form: FormIn
    warnings: list[str] = field(default_factory=list)
    # Pour chaque question : nom XLSForm d'origine et, pour un choix, nom → libellé.
    names: dict[str, str] = field(default_factory=dict)
    choices: dict[str, dict[str, str]] = field(default_factory=dict)
    # Groupes répétés : clé du groupe → (clé de la question → nom XLSForm d'origine) ; les choix
    # de ses questions sont dans `choices` sous « groupe.question ».
    repeat_names: dict[str, dict[str, str]] = field(default_factory=dict)


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list):  # contenu Kobo : un libellé par langue
        return next((str(v).strip() for v in value if v), "")
    return str(value).strip()


def _label(row: dict[str, Any], prefix: str = "label") -> str:
    """Le libellé : la colonne française s'il y en a une, sinon la première remplie."""
    plain = _text(row.get(prefix))
    columns = [k for k in row if k.lower().startswith(prefix + "::")]
    for column in columns:
        lang = column.split("::", 1)[1].lower()
        if any(lang.startswith(code) for code in LABEL_LANGS) and _text(row[column]):
            return _text(row[column])
    if plain:
        return plain
    return next((_text(row[c]) for c in columns if _text(row[c])), "")


def _lang_code(column_lang: str) -> str | None:
    lang = column_lang.strip().lower()
    lang = lang.split("(")[-1].rstrip(")").strip() if "(" in lang else lang
    for code, names in LANG_CODES.items():
        if lang in names or any(lang.startswith(n) for n in names if len(n) > 2):
            return code
    return None


def _translations(row: dict[str, Any], prefix: str = "label") -> dict[str, str]:
    """Textes des colonnes « label::Langue » reconnues, par code de langue."""
    out: dict[str, str] = {}
    for column in row:
        if not column.lower().startswith(prefix + "::"):
            continue
        code = _lang_code(column.split("::", 1)[1])
        text = _text(row[column])
        if code and text and code not in out:
            out[code] = text
    return out


def _field_translations(
    row: dict[str, Any], label: str, options: list[str], option_texts: list[dict[str, str]]
) -> dict[FormLanguage, FieldTranslation]:
    """Traductions d'une question : libellé, aide et choix, sauf la langue retenue d'origine."""
    labels, hints = _translations(row), _translations(row, "hint")
    langs = set(labels) | set(hints) | {lang for texts in option_texts for lang in texts}
    out: dict[FormLanguage, FieldTranslation] = {}
    for lang in sorted(langs):
        item_label = labels.get(lang, "")
        opts = [texts.get(lang, "") for texts in option_texts]
        if item_label == label and opts == options:
            continue  # la langue d'origine elle-même
        out[cast(FormLanguage, lang)] = FieldTranslation(
            label="" if item_label == label else item_label[:300],
            hint=hints.get(lang, "")[:300],
            options=[o[:200] for o in opts] if options else [],
        )
    return out


def _lower_keys(rows: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{str(k).strip().lower(): v for k, v in r.items() if k is not None} for r in rows]


def _sheet(workbook: Any, name: str) -> list[dict[str, Any]]:
    sheet = next((s for s in workbook.worksheets if s.title.strip().lower() == name), None)
    if sheet is None:
        return []
    rows = sheet.iter_rows(values_only=True)
    header = next(rows, None)
    if not header:
        return []
    names = [str(h).strip() if h is not None else None for h in header]
    out = []
    for values in rows:
        if values is None or all(v in (None, "") for v in values):
            continue
        out.append({n: v for n, v in zip(names, values, strict=False) if n})
    return out


def read_workbook(data: bytes) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str]:
    if len(data) > MAX_BYTES:
        raise XlsFormError("Fichier trop lourd (5 Mo au plus)")
    try:
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:  # fichier corrompu ou pas un .xlsx
        raise XlsFormError("Fichier XLSForm illisible : enregistrez-le au format .xlsx") from exc
    try:
        survey = _sheet(workbook, "survey")
        choices = _sheet(workbook, "choices")
        settings = _sheet(workbook, "settings")
    finally:
        workbook.close()
    if not survey:
        raise XlsFormError("Feuille « survey » introuvable ou vide")
    title = _text(settings[0].get("form_title")) if settings else ""
    return survey, choices, title


def _condition(
    expression: str,
    keys: dict[str, str],
    fields: dict[str, FormField],
    choices: dict[str, dict[str, str]],
) -> list[Condition] | None:
    """Une condition « relevant » simple devient une liste de conditions ; None sinon."""
    expression = expression.strip()
    if not expression:
        return []
    parts = re.split(r"\s+and\s+", expression)
    out: list[Condition] = []
    for raw in parts:
        part = raw.strip()
        while part.startswith("(") and part.endswith(")"):
            part = part[1:-1].strip()
        if match := _SELECTED.match(part):
            name, value = match.group(1), _first(match.groups()[1:])
            op = "includes"
        elif match := _COMPARE.match(part):
            name, symbol, value = match.group(1), match.group(2), _first(match.groups()[2:])
            if symbol in (">=", "<="):
                return None
            op = {"=": "equals", "!=": "not_equals", ">": "gt", "<": "lt"}[symbol]
        else:
            return None
        key = keys.get(name)
        if key is None:
            return None
        target = fields[key]
        if op in ("equals", "not_equals") and value == "":
            if op == "equals":
                return None
            out.append(Condition(key=key, op="answered"))
            continue
        shown: str | float | bool = value
        if target.type in ("select", "multiselect"):
            label = choices.get(key, {}).get(value)
            if label is None:
                return None
            shown = label
            if target.type == "select" and op == "includes":
                op = "equals"
        elif target.type == "yesno":
            if value.lower() not in ("ok", "yes", "no", "oui", "non", "1", "0", "true", "false"):
                return None
            shown = value.lower() in ("ok", "yes", "oui", "1", "true")
        elif op in ("gt", "lt"):
            try:
                shown = float(value)
            except ValueError:
                return None
        out.append(Condition(key=key, op=op, value=shown))
    return out


def _first(values: Iterable[str | None]) -> str:
    return next((v for v in values if v is not None), "")


def _bounds(expression: str, kind: str) -> tuple[float | None, float | None] | None:
    expression = expression.strip()
    if not expression:
        return None, None
    low = high = None
    for raw in re.split(r"\s+and\s+", expression):
        part = raw.strip().strip("()").strip()
        match = _LENGTH.match(part) if kind == "text" else _BOUND.match(part)
        if match is None:
            return None
        symbol, number = match.group(1), float(match.group(2))
        if symbol in (">", "<") and kind == "integer":
            number += 1 if symbol == ">" else -1
        if symbol.startswith(">"):
            low = number
        else:
            high = number
    return low, high


def convert(
    survey: list[dict[str, Any]],
    choices_rows: list[dict[str, Any]],
    title: str,
    fallback_title: str = "Formulaire importé",
) -> Imported:
    survey, choices_rows = _lower_keys(survey), _lower_keys(choices_rows)
    lists: dict[str, list[tuple[str, str]]] = {}
    # Libellés des choix dans les autres langues : liste → nom du choix → langue → texte.
    list_translations: dict[str, dict[str, dict[str, str]]] = {}
    for row in choices_rows:
        list_name = _text(row.get("list_name") or row.get("list name"))
        name = _text(row.get("name") or row.get("$autovalue"))
        if list_name and name:
            lists.setdefault(list_name, []).append((name, _label(row) or name))
            list_translations.setdefault(list_name, {})[name] = _translations(row)

    warnings: list[str] = []
    fields: dict[str, FormField] = {}
    keys: dict[str, str] = {}  # nom XLSForm → clé Trasséo
    names: dict[str, str] = {}
    choice_maps: dict[str, dict[str, str]] = {}
    repeat_names: dict[str, dict[str, str]] = {}
    taken: set[str] = set()
    groups: list[str] = []
    # Groupe répété en cours : ses questions sont rangées à part, puis forment une question
    # « repeat ». Un groupe répété dans un groupe répété est aplati dans le premier.
    repeat: dict[str, Any] | None = None
    depth = 0
    top = (fields, keys, names, choice_maps, taken)

    for line, row in enumerate(survey, start=2):
        raw_type = _text(row.get("type"))
        name = _text(row.get("name") or row.get("$autoname"))
        if not raw_type:
            continue
        base, _, rest = raw_type.partition(" ")
        base = base.lower()
        rest = rest.strip()
        label = _label(row)
        where = f"ligne {line}" + (f" ({name})" if name else "")
        if base in GROUPS:
            groups.append(label or name)
            continue
        if base in REPEATS:
            if repeat is not None:
                depth += 1
                warnings.append(
                    f"{where} : groupe répété « {label or name} » dans un autre groupe répété, "
                    "aplati dans le premier"
                )
                continue
            repeat = {
                "line": where,
                "label": (label or name or "Groupe")[:300],
                "key": field_key(name or label or "groupe", taken),
                "name": name,
                "required": _text(row.get("required")).lower() in YES,
                "count": _text(row.get("repeat_count")),
            }
            fields, keys, names, choice_maps = {}, {}, {}, {}
            taken = set()
            continue
        normalized = raw_type.lower().replace(" ", "_")
        if normalized == "end_group":
            if groups:
                groups.pop()
            continue
        if normalized == "end_repeat":
            if repeat is None:
                continue
            if depth:
                depth -= 1
                continue
            inner, inner_names, inner_choices = fields, names, choice_maps
            fields, keys, names, choice_maps, taken = top
            group, repeat = repeat, None
            if not inner:
                warnings.append(f"{group['line']} : groupe répété vide, ignoré")
                continue
            if group["count"]:
                warnings.append(
                    f"{group['line']} : nombre d'entrées « {group['count']} » non repris, "
                    "l'enquêteur ajoute les entrées une à une"
                )
            try:
                item = FormField(
                    key=group["key"],
                    label=group["label"],
                    type="repeat",
                    required=group["required"],
                    fields=list(inner.values())[:30],
                )
            except ValidationError as exc:
                warnings.append(f"{group['line']} : groupe écarté ({exc.errors()[0]['msg']})")
                continue
            if len(inner) > 30:
                warnings.append(f"{group['line']} : plus de 30 questions, la suite est ignorée")
            fields[item.key] = item
            if group["name"]:
                keys[group["name"]] = item.key
                names[item.key] = group["name"]
            repeat_names[item.key] = inner_names
            for sub, mapping in inner_choices.items():
                choice_maps[f"{item.key}.{sub}"] = mapping
            continue
        if base in SILENT:
            if base == "calculate":
                warnings.append(f"{where} : calcul non repris")
            continue
        photo = base in PHOTOS
        if base in MEDIA:
            warnings.append(
                f"{where} : question « {base} » non reprise (ajoutez les photos à l'activité)"
            )
            continue

        options: list[str] = []
        option_texts: list[dict[str, str]] = []
        if base in ("select_one", "select1", "select_multiple"):
            list_name = rest.split()[0] if rest else ""
            if " or_other" in f" {rest}":
                warnings.append(f"{where} : « or_other » non repris, ajoutez un choix « Autre »")
            pairs = lists.get(list_name, [])
            if len(pairs) < 2:
                warnings.append(
                    f"{where} : liste de choix « {list_name} » introuvable, question en texte"
                )
                kind = "text"
            else:
                kind = "multiselect" if base == "select_multiple" else "select"
                labels = list(dict.fromkeys(lbl[:200] for _, lbl in pairs))[:50]
                if len(labels) < len(pairs):
                    warnings.append(f"{where} : choix en double ou au-delà de 50 retirés")
                options = labels
                first: dict[str, str] = {}
                for choice_name, lbl in pairs:
                    first.setdefault(lbl[:200], choice_name)
                option_texts = [
                    list_translations.get(list_name, {}).get(first[lbl], {}) for lbl in labels
                ]
        elif photo:
            kind = "photo"
        elif base in TYPES:
            kind = TYPES[base]
        else:
            warnings.append(f"{where} : type « {raw_type} » non pris en charge, ignoré")
            continue

        if not label:
            label = name or "Question"
        translations = _field_translations(row, label, options, option_texts)
        hint_prefix = " / ".join(g for g in groups if g) if kind != "note" else ""
        hint = _label(row, "hint")
        if hint_prefix:
            hint = f"{hint_prefix} — {hint}" if hint else hint_prefix
        key = field_key(name or label, taken)

        low = high = None
        constraint = _text(row.get("constraint"))
        if constraint and kind in ("integer", "number", "text"):
            bounds = _bounds(constraint, kind)
            if bounds is None:
                warnings.append(f"{where} : contrôle « {constraint} » non repris")
            else:
                low, high = bounds
        elif constraint:
            warnings.append(f"{where} : contrôle « {constraint} » non repris")
        if base == "range":
            params = _text(row.get("parameters"))
            for part in params.split():
                k, _, v = part.partition("=")
                try:
                    if k == "start":
                        low = float(v)
                    elif k == "end":
                        high = float(v)
                except ValueError:
                    pass

        conditions: list[Condition] = []
        relevant = _text(row.get("relevant"))
        if relevant:
            parsed = _condition(relevant, keys, fields, choice_maps)
            if parsed is None or len(parsed) > 5:
                warnings.append(
                    f"{where} : condition d'affichage « {relevant} » non reprise, "
                    "la question sera toujours posée"
                )
            else:
                conditions = parsed

        try:
            item = FormField(
                key=key,
                label=label[:300],
                type=kind,
                required=_text(row.get("required")).lower() in YES and not photo,
                options=options,
                hint=hint[:300],
                min=low,
                max=high,
                show_if=conditions,
                translations=translations,
            )
        except ValidationError as exc:
            warnings.append(f"{where} : question écartée ({exc.errors()[0]['msg']})")
            continue
        fields[key] = item
        if name:
            keys[name] = key
            names[key] = name
        if options:
            list_name = rest.split()[0]
            choice_maps[key] = {n: lbl[:200] for n, lbl in lists.get(list_name, [])}
        if photo:
            warnings.append(
                f"{where} : photo reprise comme facultative (les photos déjà prises dans "
                "KoboToolbox ne sont pas récupérées)"
            )
        if len(fields) >= MAX_FIELDS:
            warnings.append(f"Plus de {MAX_FIELDS} questions : la suite n'est pas reprise")
            break

    if repeat is not None:
        warnings.append(f"{repeat['line']} : groupe répété sans « end_repeat », ignoré")
        fields, keys, names, choice_maps, taken = top
    if not fields:
        raise XlsFormError("Aucune question reprise dans ce formulaire")
    form_title = (title or fallback_title).strip()[:300]
    if len(form_title) < 3:
        form_title = "Formulaire importé"
    form = FormIn(title=form_title, fields=list(fields.values()))
    return Imported(
        form=form,
        warnings=warnings,
        names=names,
        choices=choice_maps,
        repeat_names=repeat_names,
    )


def from_xlsx(data: bytes, filename: str = "") -> Imported:
    survey, choices, title = read_workbook(data)
    stem = re.sub(r"\.[A-Za-z0-9]+$", "", filename).replace("_", " ").strip()
    return convert(survey, choices, title, stem or "Formulaire importé")
