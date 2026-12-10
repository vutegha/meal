"""Serveur MCP de Trasséo (recommandation C10) : un assistant IA (Claude, ChatGPT, Copilot…)
interroge les données d'un espace en lecture seule, avec un jeton « Accès API ».

Transport « Streamable HTTP » du Model Context Protocol, réponses JSON seulement : le client
envoie ses messages JSON-RPC en POST sur `/api/v1/mcp`, avec `Authorization: Bearer trs_…`.
Les outils reprennent les tables de l'accès API (C5) : mêmes droits, mêmes projets, jamais de
données personnelles ni de photos, positions arrondies à environ 1 km.
"""

import json
from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Request, Response, status
from fastapi.exceptions import HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api import data_api
from app.api.data_api import TokenDep
from app.api.deps import SessionDep
from app.models.api_token import ApiToken
from app.schemas.project import IttStep

router = APIRouter(prefix="/mcp", tags=["accès API"])

SUPPORTED_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26")
MAX_ROWS = 300
INSTRUCTIONS = (
    "Données de suivi-évaluation (MEAL) d'une organisation sur Trasséo : projets, indicateurs, "
    "tableau de suivi des indicateurs (ITT), valeurs saisies, formulaires et réponses "
    "anonymisées. Lecture seule. Commencez par list_projects pour connaître les codes projet, "
    "puis filtrez les autres outils avec project_code."
)

PROJECT_CODE = {
    "type": "string",
    "description": "Code du projet (par exemple EDU-BK-02). Sans code : tous les projets.",
}

Rows = list[dict[str, Any]]
Handler = Callable[[AsyncSession, ApiToken, dict[str, Any]], Awaitable[Rows]]


def _code(args: dict[str, Any]) -> str | None:
    value = args.get("project_code")
    return str(value) if value else None


async def _projects(session: AsyncSession, token: ApiToken, args: dict[str, Any]) -> Rows:
    return await data_api.projects_rows(session, token)


async def _indicators(session: AsyncSession, token: ApiToken, args: dict[str, Any]) -> Rows:
    return await data_api.indicators_rows(session, token, _code(args))


async def _itt(session: AsyncSession, token: ApiToken, args: dict[str, Any]) -> Rows:
    steps: dict[str, IttStep] = {"month": "month", "quarter": "quarter", "year": "year"}
    step = steps.get(str(args.get("step") or "quarter"))
    if step is None:
        raise ValueError("step : month, quarter ou year")
    return await data_api.itt_rows(session, token, step, _code(args))


async def _values(session: AsyncSession, token: ApiToken, args: dict[str, Any]) -> Rows:
    return await data_api.values_rows(session, token, _code(args))


async def _forms(session: AsyncSession, token: ApiToken, args: dict[str, Any]) -> Rows:
    return await data_api.forms_rows(session, token, _code(args))


async def _submissions(session: AsyncSession, token: ApiToken, args: dict[str, Any]) -> Rows:
    try:
        form_id = UUID(str(args.get("form_id")))
    except ValueError as exc:
        raise ValueError("form_id : identifiant de formulaire attendu (voir list_forms)") from exc
    skip = args.get("skip") or 0
    if not isinstance(skip, int) or skip < 0:
        raise ValueError("skip : entier positif attendu")
    return await data_api.submissions_rows(session, token, form_id, skip)


TOOLS: dict[str, tuple[str, str, dict[str, Any], Handler]] = {
    "list_projects": (
        "Projets",
        "Projets en cours de l'espace accessibles avec ce jeton : code, intitulé, bailleur, "
        "statut, dates, devise, zones et groupes cibles.",
        {},
        _projects,
    ),
    "list_indicators": (
        "Indicateurs",
        "Indicateurs des projets : niveau du cadre logique, unité, base, cible, réalisé, taux "
        "d'atteinte, attendu à date et état (sur la bonne voie, en retard…).",
        {"project_code": PROJECT_CODE},
        _indicators,
    ),
    "get_itt": (
        "Tableau de suivi des indicateurs (ITT)",
        "ITT en format long : une ligne par indicateur et par période, avec cible, réalisé, "
        "écart et taux.",
        {
            "project_code": PROJECT_CODE,
            "step": {
                "type": "string",
                "enum": ["month", "quarter", "year"],
                "description": "Pas des périodes (trimestre par défaut).",
            },
        },
        _itt,
    ),
    "list_indicator_values": (
        "Valeurs d'indicateurs",
        "Valeurs saisies par période, ventilées ou non (sexe, âge, lieu…), sans commentaire, "
        "source ni auteur.",
        {"project_code": PROJECT_CODE},
        _values,
    ),
    "list_forms": (
        "Formulaires",
        "Formulaires de collecte : identifiant (form_id), intitulé, statut et version.",
        {"project_code": PROJECT_CODE},
        _forms,
    ),
    "get_form_submissions": (
        "Réponses à un formulaire",
        "Réponses validées ou à vérifier, une colonne par question, sans les questions "
        "personnelles ni les photos, positions arrondies à environ 1 km. Par pages de 5 000 "
        "(skip). Seulement si le jeton autorise les réponses.",
        {
            "form_id": {"type": "string", "description": "Identifiant donné par list_forms."},
            "skip": {"type": "integer", "minimum": 0, "description": "Réponses à sauter."},
        },
        _submissions,
    ),
}


def _tools(token: ApiToken) -> list[dict[str, Any]]:
    out = []
    for name, (title, description, props, _) in TOOLS.items():
        if name == "get_form_submissions" and not token.include_submissions:
            continue
        schema: dict[str, Any] = {"type": "object", "properties": props}
        if name == "get_form_submissions":
            schema["required"] = ["form_id"]
        out.append(
            {
                "name": name,
                "title": title,
                "description": description,
                "inputSchema": schema,
                "annotations": {"readOnlyHint": True, "openWorldHint": False},
            }
        )
    return out


def _clean(rows: Rows) -> Rows:
    return [{k: data_api._cell(v) for k, v in row.items()} for row in rows]


async def _call(session: AsyncSession, token: ApiToken, params: dict[str, Any]) -> dict[str, Any]:
    name = params.get("name")
    args = params.get("arguments") or {}
    allowed = {t["name"] for t in _tools(token)}
    if name not in allowed or not isinstance(args, dict):
        raise _RpcError(-32602, f"Outil inconnu : {name}")
    try:
        rows = _clean(await TOOLS[str(name)][3](session, token, args))
    except (ValueError, HTTPException) as exc:
        message = exc.detail if isinstance(exc, HTTPException) else str(exc)
        return {"content": [{"type": "text", "text": str(message)}], "isError": True}
    shown = rows[:MAX_ROWS]
    payload: dict[str, Any] = {"total": len(rows), "rows": shown}
    if len(rows) > MAX_ROWS:
        payload["note"] = (
            f"{MAX_ROWS} premières lignes sur {len(rows)} : filtrez avec project_code."
        )
    return {
        "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}],
        "structuredContent": payload,
        "isError": False,
    }


class _RpcError(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code, self.message = code, message


async def _dispatch(
    session: AsyncSession, token: ApiToken, method: str, params: dict[str, Any]
) -> dict[str, Any]:
    if method == "initialize":
        asked = params.get("protocolVersion")
        version = asked if asked in SUPPORTED_VERSIONS else SUPPORTED_VERSIONS[0]
        return {
            "protocolVersion": version,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "trasseo", "title": "Trasséo", "version": "1.0.0"},
            "instructions": INSTRUCTIONS,
        }
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": _tools(token)}
    if method == "tools/call":
        return await _call(session, token, params)
    raise _RpcError(-32601, f"Méthode non prise en charge : {method}")


def _error(id_: Any, code: int, message: str) -> JSONResponse:
    return JSONResponse({"jsonrpc": "2.0", "id": id_, "error": {"code": code, "message": message}})


@router.post("")
async def mcp(request: Request, token: TokenDep, session: SessionDep) -> Response:
    try:
        message = await request.json()
    except ValueError:
        return _error(None, -32700, "JSON illisible")
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        return _error(None, -32600, "Message JSON-RPC 2.0 attendu (un seul par requête)")
    method = message.get("method")
    if "id" not in message:
        # Notification (« notifications/initialized »…) ou réponse : rien à renvoyer.
        return Response(status_code=status.HTTP_202_ACCEPTED)
    id_ = message["id"]
    params = message.get("params") or {}
    if not isinstance(method, str) or not isinstance(params, dict):
        return _error(id_, -32600, "Requête invalide")
    try:
        result = await _dispatch(session, token, method, params)
    except _RpcError as exc:
        return _error(id_, exc.code, exc.message)
    return JSONResponse({"jsonrpc": "2.0", "id": id_, "result": result})


@router.get("")
async def mcp_stream() -> Response:
    """Pas de flux SSE ouvert par le serveur : les réponses arrivent en JSON."""
    return Response(status_code=status.HTTP_405_METHOD_NOT_ALLOWED, headers={"Allow": "POST"})
