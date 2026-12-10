"""Langues de l'application : français (par défaut) et anglais.

Le texte source reste en français dans le code ; `en.py` en donne la traduction anglaise, clé par
clé (le texte français sert de clé, comme un msgid gettext).

- `tr(texte, langue, **valeurs)` traduit un texte connu à l'avance, puis remplit ses `{valeurs}` :
  intitulés des documents produits (TdR, rapports, exports), e-mails, SMS.
- `translate_message(message)` traduit un message déjà composé, par exemple le `detail` d'une
  erreur de l'API : il est retrouvé tel quel, ou reconnu grâce à un modèle à `{valeurs}` du
  catalogue (« Votre formule permet {limit} projets… »). Le code qui lève les erreurs n'a donc
  pas à connaître la langue de la personne.

La langue de la requête en cours (en-tête Accept-Language, posé par l'interface) est gardée dans
une variable de contexte (`current()`), positionnée par `LanguageMiddleware`.
"""

import re
from collections.abc import Awaitable, Callable, MutableMapping
from contextvars import ContextVar
from functools import cache
from typing import Annotated, Any

from pydantic import PlainSerializer

from app.i18n.en import EN

LANGUAGES = ("fr", "en")
DEFAULT_LANGUAGE = "fr"
# Langues de l'interface en plus du français et de l'anglais (agents de terrain, saisie) : les
# textes produits par le serveur (e-mails, documents, erreurs) passent dans la langue la plus
# proche que le serveur connaît.
UI_LANGUAGES = ("fr", "en", "sw", "ln", "pt")
SERVER_FALLBACK = {"sw": "fr", "ln": "fr", "pt": "en"}

_current: ContextVar[str] = ContextVar("language", default=DEFAULT_LANGUAGE)


def normalize(value: str | None) -> str | None:
    """« en-GB » → « en » ; None si la langue n'est pas proposée."""
    if not value:
        return None
    code = value.strip().lower().replace("_", "-").split("-")[0]
    code = SERVER_FALLBACK.get(code, code)
    return code if code in LANGUAGES else None


def from_accept_language(header: str | None) -> str:
    """Langue proposée la mieux classée dans l'en-tête Accept-Language, sinon le français."""
    if not header:
        return DEFAULT_LANGUAGE
    ranked: list[tuple[float, int, str]] = []
    for index, part in enumerate(header.split(",")):
        tag, _, params = part.strip().partition(";")
        quality = 1.0
        for param in params.split(";"):
            key, _, value = param.strip().partition("=")
            if key == "q":
                try:
                    quality = float(value)
                except ValueError:
                    quality = 0.0
        if (code := normalize(tag)) and quality > 0:
            ranked.append((-quality, index, code))
    return min(ranked)[2] if ranked else DEFAULT_LANGUAGE


def current() -> str:
    return _current.get()


def set_current(language: str | None) -> None:
    _current.set(normalize(language) or DEFAULT_LANGUAGE)


def resolve(language: str | None) -> str:
    """Langue donnée si elle est proposée, sinon celle de la requête en cours."""
    return normalize(language) or current()


def tr(text: str, language: str | None = None, /, **values: Any) -> str:
    """Traduction de `text` (texte français du catalogue), avec ses `{valeurs}` remplies."""
    lang = resolve(language)
    out = EN.get(text, text) if lang == "en" else text
    return out.format(**values) if values else out


_PLACEHOLDER = re.compile(r"\{(\w+)\}")


@cache
def _patterns() -> list[tuple[re.Pattern[str], str]]:
    """Modèles du catalogue à `{valeurs}`, du plus long au plus court (le plus précis d'abord)."""
    patterns = []
    for source, target in sorted(EN.items(), key=lambda item: -len(item[0])):
        if not _PLACEHOLDER.search(source):
            continue
        regex = ""
        position = 0
        seen: set[str] = set()
        for match in _PLACEHOLDER.finditer(source):
            name = match.group(1)
            regex += re.escape(source[position : match.start()])
            # Une même valeur répétée (« Prévu ({c}) … Dépensé ({c}) ») : la même partie du texte.
            regex += f"(?P={name})" if name in seen else f"(?P<{name}>.+?)"
            seen.add(name)
            position = match.end()
        regex += re.escape(source[position:])
        patterns.append((re.compile(regex, re.DOTALL), target))
    return patterns


def translate_message(message: str, language: str | None = None) -> str:
    """Traduit un message déjà composé (erreur, état d'une tâche) ; inchangé s'il est inconnu."""
    if resolve(language) != "en" or not message:
        return message
    if message in EN:
        return EN[message]
    for regex, target in _patterns():
        if match := regex.fullmatch(message):
            # Les valeurs peuvent être elles-mêmes des mots connus (« Projet » introuvable).
            values = {k: translate_message(v, "en") for k, v in match.groupdict().items()}
            return target.format(**values)
    return message


# Texte venu de la base (erreur d'une tâche, d'un document…) traduit à la sortie de l'API.
LocalizedStr = Annotated[
    str, PlainSerializer(lambda value: translate_message(value), return_type=str)
]

Scope = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[MutableMapping[str, Any]]]
Send = Callable[[MutableMapping[str, Any]], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]


class LanguageMiddleware:
    """Langue de la requête : paramètre `?lang=`, sinon en-tête Accept-Language."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            headers = dict(scope.get("headers") or [])
            query = scope.get("query_string", b"").decode("latin-1")
            asked = next(
                (p[5:] for p in query.split("&") if p.startswith("lang=")),
                None,
            )
            language = normalize(asked) or from_accept_language(
                headers.get(b"accept-language", b"").decode("latin-1")
            )
            token = _current.set(language)
            try:
                await self.app(scope, receive, send)
            finally:
                _current.reset(token)
            return
        await self.app(scope, receive, send)
