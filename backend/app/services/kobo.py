"""Connexion à KoboToolbox : liste des formulaires, import d'un formulaire et récupération de
ses réponses (API v2, jeton personnel de l'organisation stocké chiffré).

Seuls les serveurs en https sur une adresse publique sont acceptés, sans suivre de
redirection : un administrateur ne doit pas pouvoir faire sonder le réseau interne.
"""

import asyncio
import ipaddress
import socket
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID, uuid5

import httpx

from app.schemas.form import FormField
from app.services import xlsform
from app.services.forms import InvalidAnswers, validate_answers

SERVERS = ("https://kf.kobotoolbox.org", "https://eu.kobotoolbox.org")
TIMEOUT = 30
PAGE = 500
MAX_RECORDS = 10_000
# Espace des identifiants : une réponse Kobo donne toujours le même client_uuid.
NAMESPACE = UUID("5b0f6d1e-6c43-4f0a-9a2b-6b6f626f7472")


class KoboError(Exception):
    pass


def normalize_server(url: str) -> str:
    url = url.strip().rstrip("/")
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.path not in ("", "/"):
        raise KoboError("Adresse du serveur attendue sous la forme https://kf.kobotoolbox.org")
    if parts.port not in (None, 443) or parts.username or parts.query:
        raise KoboError("Adresse du serveur non autorisée")
    return f"https://{parts.hostname.lower()}"


def _check_public(host: str) -> None:
    try:
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    except (OSError, UnicodeError):
        raise KoboError("Serveur KoboToolbox introuvable") from None
    for info in infos:
        if not ipaddress.ip_address(info[4][0]).is_global:
            raise KoboError("Ce serveur pointe vers une adresse privée")


@dataclass
class Client:
    server: str
    token: str

    async def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        host = urlsplit(self.server).hostname or ""
        if self.server not in SERVERS:
            await asyncio.to_thread(_check_public, host)
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT, follow_redirects=False) as client:
                response = await client.get(
                    f"{self.server}{path}",
                    params={"format": "json", **(params or {})},
                    headers={"Authorization": f"Token {self.token}", "Accept": "application/json"},
                )
        except httpx.HTTPError:
            raise KoboError("KoboToolbox ne répond pas, réessayez plus tard") from None
        if response.status_code in (401, 403):
            raise KoboError("Jeton KoboToolbox refusé : vérifiez-le dans les réglages")
        if response.status_code == 404:
            raise KoboError("Formulaire KoboToolbox introuvable")
        if response.status_code != 200:
            status = response.status_code
            raise KoboError(f"KoboToolbox a répondu {status}")
        try:
            return response.json()
        except ValueError:
            raise KoboError("Réponse inattendue de KoboToolbox") from None

    async def assets(self) -> list[dict[str, Any]]:
        data = await self.get("/api/v2/assets/", {"asset_type": "survey", "limit": 200})
        out = []
        for item in data.get("results", []):
            if not isinstance(item, dict) or not item.get("uid"):
                continue
            out.append(
                {
                    "uid": str(item["uid"])[:40],
                    "name": str(item.get("name") or item["uid"])[:300],
                    "deployed": bool(item.get("has_deployment")),
                    "submissions": int(item.get("deployment__submission_count") or 0),
                }
            )
        return out

    async def form(self, uid: str) -> xlsform.Imported:
        data = await self.get(f"/api/v2/assets/{_uid(uid)}/")
        content = data.get("content") or {}
        settings = content.get("settings") or {}
        title = str(settings.get("form_title") or data.get("name") or "")
        return xlsform.convert(
            [r for r in content.get("survey", []) if isinstance(r, dict)],
            [r for r in content.get("choices", []) if isinstance(r, dict)],
            title,
        )

    async def records(self, uid: str) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        start = 0
        while len(out) < MAX_RECORDS:
            data = await self.get(
                f"/api/v2/assets/{_uid(uid)}/data/", {"limit": PAGE, "start": start}
            )
            page = [r for r in data.get("results", []) if isinstance(r, dict)]
            out.extend(page)
            if not data.get("next") or not page:
                break
            start += len(page)
        return out[:MAX_RECORDS]


def _uid(uid: str) -> str:
    clean = "".join(c for c in uid if c.isalnum())
    if not clean or len(clean) > 40:
        raise KoboError("Identifiant de formulaire KoboToolbox invalide")
    return clean


@dataclass
class Converted:
    answers: dict[str, Any]
    client_uuid: UUID
    collected_at: datetime | None
    latitude: float | None
    longitude: float | None


def _entries(field: FormField, raw: Any, imported: xlsform.Imported) -> list[dict[str, Any]] | None:
    """Groupe répété Kobo : une liste d'objets aux clés « groupe/question »."""
    if not isinstance(raw, list):
        return None
    subs = {f.key: f for f in field.fields}
    out = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        by_name = {str(path).rsplit("/", 1)[-1]: value for path, value in item.items()}
        entry: dict[str, Any] = {}
        for key, name in imported.repeat_names.get(field.key, {}).items():
            sub = subs.get(key)
            if sub is None or name not in by_name:
                continue
            entry[key] = _value(sub, by_name[name], imported.choices.get(f"{field.key}.{key}", {}))
        out.append(entry)
    return out


def _value(field: FormField, raw: Any, choices: dict[str, str]) -> Any:
    if raw is None or raw == "" or field.type == "photo":
        # Les photos restent dans KoboToolbox (pièces jointes non récupérées).
        return None
    text = str(raw).strip()
    if field.type == "select":
        return choices.get(text, text)
    if field.type == "multiselect":
        return [choices.get(v, v) for v in text.split()]
    if field.type == "yesno":
        low = text.lower()
        if low in ("ok", "yes", "oui", "true", "1"):
            return True
        if low in ("no", "non", "false", "0"):
            return False
        return text
    if field.type == "geopoint":
        parts = text.split()
        if len(parts) >= 2:
            return {"latitude": parts[0], "longitude": parts[1]}
        return text
    if field.type == "time":
        return text[:5]
    if field.type == "date":
        return text[:10]
    return raw


def convert_record(
    record: dict[str, Any],
    fields: list[FormField],
    imported: xlsform.Imported,
    form_id: UUID,
) -> Converted:
    """Réponse Kobo → réponses Trasséo contrôlées (InvalidAnswers sinon)."""
    by_name: dict[str, Any] = {}
    for path, value in record.items():
        if path.startswith("_") or path.startswith("meta/") or path.startswith("formhub/"):
            continue
        by_name[path.rsplit("/", 1)[-1]] = value
    known = {f.key: f for f in fields}
    answers: dict[str, Any] = {}
    for key, name in imported.names.items():
        field = known.get(key)
        if field is None or name not in by_name:
            continue
        if field.type == "repeat":
            answers[key] = _entries(field, by_name[name], imported)
        else:
            answers[key] = _value(field, by_name[name], imported.choices.get(key, {}))
    clean = validate_answers(fields, answers)
    ident = str(record.get("_uuid") or record.get("meta/instanceID") or record.get("_id") or "")
    if not ident:
        raise InvalidAnswers("Réponse sans identifiant")
    when = None
    if stamp := record.get("_submission_time"):
        try:
            when = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
            if when.tzinfo is None:
                when = when.replace(tzinfo=UTC)
        except ValueError:
            when = None
    lat = lon = None
    geo = record.get("_geolocation")
    if isinstance(geo, list) and len(geo) == 2:
        y, x = geo
        if isinstance(y, int | float) and isinstance(x, int | float) and -90 <= y <= 90:
            lat, lon = (float(y), float(x)) if -180 <= x <= 180 else (None, None)
    return Converted(
        answers=clean,
        client_uuid=uuid5(NAMESPACE, f"{form_id}:{ident}"),
        collected_at=when,
        latitude=lat,
        longitude=lon,
    )
