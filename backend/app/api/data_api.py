"""API de lecture des données de l'organisation, pour Power BI, Excel ou un autre outil.

Un administrateur crée un jeton (« trs_… ») dans Organisation > Accès API. Le jeton se passe dans
l'en-tête `Authorization: Bearer trs_…` et ouvre, en lecture seule, des tables plates :
projets, indicateurs, ITT par période, valeurs saisies et, si le jeton le permet, réponses aux
formulaires. Chaque table se lit en JSON (`{"value": [...]}`, la forme qu'attend Power BI) ou
en CSV (`?format=csv`).

Ce que les flux ne donnent jamais : questions « Donnée personnelle », photos, plaintes, noms
des membres, commentaires libres des valeurs, positions exactes (arrondies à environ 1 km).
"""

import csv
import io
import json
import secrets
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import OrgAdmin, SessionDep, plan_feature
from app.core.crypto import token_hash
from app.core.db import bind_org, system_session
from app.models import (
    ApiToken,
    CollectionForm,
    FormSubmission,
    Indicator,
    IndicatorValue,
    LogframeNode,
    Organization,
    Project,
)
from app.schemas.api_token import ApiTokenCreate, ApiTokenCreated, ApiTokenOut
from app.schemas.project import IttStep
from app.services import audit, billing, itt, ratelimit, retention
from app.services import projects as svc

router = APIRouter(
    prefix="/orgs/{org_id}/api-tokens",
    tags=["accès API"],
    dependencies=[plan_feature("data_api")],
)
data_router = APIRouter(prefix="/data", tags=["accès API"])

PREFIX = "trs_"
INVALID = "Jeton d'accès inconnu, expiré ou retiré"
MISSING = "Jeton d'accès manquant : en-tête « Authorization: Bearer trs_… »"
TOO_MANY = "Trop de requêtes avec ce jeton, réessayer dans une heure"
NO_SUBMISSIONS = "Ce jeton ne donne pas accès aux réponses aux formulaires"
UNKNOWN_PROJECT = "Projet introuvable pour ce jeton"
# Essais de jetons inconnus par adresse IP et par quart d'heure.
MAX_MISSES = 30
# Requêtes par jeton et par heure (une actualisation Power BI en fait une par table).
MAX_PER_HOUR = 1000
# L'usage d'un jeton n'est inscrit au journal qu'une fois par heure.
LOG_EVERY = timedelta(hours=1)
# Nombre maximal de réponses par requête ; au-delà, paginer avec `skip`.
PAGE = 5000
# Positions arrondies à 2 décimales (environ 1 km).
DECIMALS = 2

Format = Literal["json", "csv"]


# --- Gestion des jetons (administrateur) ---------------------------------------------------


@router.get("", response_model=list[ApiTokenOut])
async def list_tokens(org_id: UUID, _: OrgAdmin, session: SessionDep) -> list[ApiToken]:
    rows = await session.scalars(
        select(ApiToken)
        .where(ApiToken.organization_id == org_id)
        .order_by(ApiToken.created_at.desc())
    )
    return list(rows)


@router.post("", response_model=ApiTokenCreated, status_code=status.HTTP_201_CREATED)
async def create_token(
    org_id: UUID, body: ApiTokenCreate, member: OrgAdmin, session: SessionDep
) -> ApiTokenCreated:
    for project_id in body.project_ids:
        await svc.get_project(session, org_id, project_id)
    token = PREFIX + secrets.token_urlsafe(32)
    row = ApiToken(
        organization_id=org_id,
        name=body.name.strip(),
        prefix=token[:8],
        token_hash=token_hash(token),
        project_ids=[str(p) for p in dict.fromkeys(body.project_ids)],
        include_submissions=body.include_submissions,
        expires_at=datetime.now(UTC) + timedelta(days=body.days) if body.days else None,
        created_by=member.user_id,
        use_count=0,
    )
    session.add(row)
    await session.flush()
    audit.record(
        session,
        organization_id=org_id,
        actor_id=member.user_id,
        action="api_token.created",
        entity_type="api_token",
        entity_id=row.id,
        data={
            "name": row.name,
            "projects": len(row.project_ids) or "all",
            "submissions": row.include_submissions,
            "days": body.days,
        },
    )
    await session.commit()
    await session.refresh(row)
    return ApiTokenCreated(**ApiTokenOut.model_validate(row).model_dump(), token=token)


@router.delete("/{token_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_token(org_id: UUID, token_id: UUID, member: OrgAdmin, session: SessionDep) -> None:
    row = await session.scalar(
        select(ApiToken).where(ApiToken.id == token_id, ApiToken.organization_id == org_id)
    )
    if row is None:
        raise svc.not_found("Jeton")
    if row.revoked_at is None:
        row.revoked_at = datetime.now(UTC)
        audit.record(
            session,
            organization_id=org_id,
            actor_id=member.user_id,
            action="api_token.revoked",
            entity_type="api_token",
            entity_id=row.id,
            data={"name": row.name},
        )
    await session.commit()


# --- Lecture avec un jeton -----------------------------------------------------------------


async def _token(
    request: Request,
    session: SessionDep,
    authorization: Annotated[str | None, Header()] = None,
) -> ApiToken:
    """Retrouve le jeton (hors RLS), vérifie la formule de l'organisation, puis limite la
    session de la requête à cette organisation pour toutes les lectures qui suivent."""
    scheme, _, raw = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not raw.strip().startswith(PREFIX):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, MISSING)
    ip = request.client.host if request.client else "inconnue"
    misses = f"api-miss:{ip}"
    if await ratelimit.failures(misses) >= MAX_MISSES:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, "Trop de tentatives, réessayer plus tard"
        )
    now = datetime.now(UTC)
    async with system_session() as system:
        row = await system.scalar(
            select(ApiToken).where(ApiToken.token_hash == token_hash(raw.strip()))
        )
        valid = (
            row is not None
            and row.revoked_at is None
            and (row.expires_at is None or row.expires_at > now)
        )
        if not valid or row is None:
            await ratelimit.add_failure(misses, 15 * 60)
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, INVALID)
        suspended = await system.scalar(
            select(Organization.suspended_at).where(Organization.id == row.organization_id)
        )
        if suspended is not None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, INVALID)
        system.expunge(row)
    used = f"api-use:{row.id}"
    if await ratelimit.failures(used) >= MAX_PER_HOUR:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, TOO_MANY)
    await ratelimit.add_failure(used, 3600)
    await bind_org(session, row.organization_id)
    await billing.require_feature(session, row.organization_id, "data_api")
    stored = await session.get(ApiToken, row.id)
    if stored is not None:
        stored.use_count = (stored.use_count or 0) + 1
        if stored.last_used_at is None or now - stored.last_used_at >= LOG_EVERY:
            audit.record(
                session,
                organization_id=row.organization_id,
                actor_id=None,
                action="api_token.used",
                entity_type="api_token",
                entity_id=row.id,
                data={"name": row.name, "path": request.url.path},
            )
        stored.last_used_at = now
        await session.commit()
    return row


TokenDep = Annotated[ApiToken, Depends(_token)]


async def _projects(
    session: AsyncSession, token: ApiToken, project_code: str | None = None
) -> list[Project]:
    query = select(Project).where(
        Project.organization_id == token.organization_id, Project.archived_at.is_(None)
    )
    if project_code:
        query = query.where(func.lower(Project.code) == project_code.strip().lower())
    if token.project_ids:
        query = query.where(Project.id.in_([UUID(str(p)) for p in token.project_ids]))
    return list(await session.scalars(query.order_by(Project.code)))


def _cell(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, list):
        return "; ".join(str(_cell(v)) for v in value)
    if isinstance(value, dict):
        return "; ".join(f"{k}={_cell(v)}" for k, v in value.items())
    return value


def _table(rows: list[dict[str, Any]], fmt: Format, name: str) -> Response:
    clean = [{k: _cell(v) for k, v in row.items()} for row in rows]
    if fmt == "csv":
        columns: dict[str, None] = {}
        for row in clean:
            columns.update(dict.fromkeys(row))
        out = io.StringIO()
        writer = csv.DictWriter(out, fieldnames=list(columns))
        writer.writeheader()
        writer.writerows(clean)
        return Response(
            # BOM : Excel ouvre le fichier en UTF-8 (accents corrects).
            "﻿" + out.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="trasseo-{name}.csv"'},
        )
    return Response(
        json.dumps({"value": clean}, ensure_ascii=False),
        media_type="application/json",
    )


@data_router.get("")
async def catalog(token: TokenDep) -> dict[str, Any]:
    """Tables disponibles avec ce jeton (point de départ pour Power BI)."""
    tables = ["projects", "indicators", "itt", "indicator_values", "forms"]
    if token.include_submissions:
        tables.append("forms/{form_id}/submissions")
    return {
        "name": token.name,
        "expires_at": token.expires_at.isoformat() if token.expires_at else None,
        "tables": tables,
        "formats": ["json", "csv"],
    }


async def projects_rows(session: AsyncSession, token: ApiToken) -> list[dict[str, Any]]:
    return [
        {
            "project_id": p.id,
            "code": p.code,
            "title": p.title,
            "donor": p.donor,
            "status": p.status.value if hasattr(p.status, "value") else p.status,
            "start_date": p.start_date,
            "end_date": p.end_date,
            "currency": p.currency,
            "zones": p.zones,
            "target_groups": p.target_groups,
        }
        for p in await _projects(session, token)
    ]


@data_router.get("/projects")
async def projects_table(token: TokenDep, session: SessionDep, format: Format = "json") -> Response:
    return _table(await projects_rows(session, token), format, "projets")


async def indicators_rows(
    session: AsyncSession, token: ApiToken, project_code: str | None = None
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    today = date.today()
    for project in await _projects(session, token, project_code):
        indicators = await svc.list_indicators(session, project.id)
        nodes = {
            n.id: n
            for n in await session.scalars(
                select(LogframeNode).where(LogframeNode.project_id == project.id)
            )
        }
        for out in await svc.indicator_outs(session, indicators, today):
            node = nodes.get(out.node_id)
            rows.append(
                {
                    "project_id": project.id,
                    "project_code": project.code,
                    "indicator_id": out.id,
                    "code": out.code,
                    "common_code": out.common_code,
                    "name": out.name,
                    "level": node.level.value if node else "",
                    "result": f"{node.code} {node.title}".strip() if node else "",
                    "unit": out.unit,
                    "aggregation": out.aggregation.value,
                    "direction": out.direction,
                    "baseline": out.baseline,
                    "target": out.target,
                    "achieved": out.achieved,
                    "achievement_rate": out.achievement_rate,
                    "expected_to_date": out.expected_to_date,
                    "status": out.status,
                    "frequency": out.frequency,
                    "disaggregations": out.disaggregations,
                }
            )
    return rows


@data_router.get("/indicators")
async def indicators_table(
    token: TokenDep, session: SessionDep, format: Format = "json"
) -> Response:
    return _table(await indicators_rows(session, token), format, "indicateurs")


async def itt_rows(
    session: AsyncSession, token: ApiToken, step: IttStep, project_code: str | None = None
) -> list[dict[str, Any]]:
    """ITT en format long : une ligne par indicateur et par période (cible, réalisé, écart)."""
    rows: list[dict[str, Any]] = []
    for project in await _projects(session, token, project_code):
        table = await itt.build(session, project, step)
        for row in table.rows:
            for period, cell in zip(table.periods, row.cells, strict=True):
                if cell.target is None and cell.actual is None:
                    continue
                rows.append(
                    {
                        "project_code": project.code,
                        "indicator_id": row.indicator_id,
                        "indicator_code": row.code,
                        "indicator": row.name,
                        "period_start": period.start,
                        "period_end": period.end,
                        "period": period.label,
                        "target": cell.target,
                        "actual": cell.actual,
                        "gap": cell.gap,
                        "rate": cell.rate,
                    }
                )
    return rows


@data_router.get("/itt")
async def itt_table(
    token: TokenDep,
    session: SessionDep,
    step: IttStep = "quarter",
    format: Format = "json",
) -> Response:
    """ITT en format long : une ligne par indicateur et par période (cible, réalisé, écart)."""
    return _table(await itt_rows(session, token, step), format, f"itt-{step}")


async def values_rows(
    session: AsyncSession, token: ApiToken, project_code: str | None = None
) -> list[dict[str, Any]]:
    """Valeurs saisies, ventilées ou non (sans commentaire, source ni auteur)."""
    projects = {p.id: p for p in await _projects(session, token, project_code)}
    if not projects:
        return []
    result = await session.execute(
        select(IndicatorValue, Indicator.code, Indicator.project_id)
        .join(Indicator, Indicator.id == IndicatorValue.indicator_id)
        .where(Indicator.project_id.in_(list(projects)))
        .order_by(Indicator.project_id, Indicator.code, IndicatorValue.period_end)
    )
    rows: list[dict[str, Any]] = []
    for value, code, project_id in result.all():
        dims = value.disaggregation or {}
        rows.append(
            {
                "project_code": projects[project_id].code,
                "indicator_id": value.indicator_id,
                "indicator_code": code,
                "period_start": value.period_start,
                "period_end": value.period_end,
                "value": value.value,
                "numerator": value.numerator,
                "denominator": value.denominator,
                "dimension": next(iter(dims), "") if len(dims) == 1 else "",
                "category": next(iter(dims.values()), "") if len(dims) == 1 else "",
                "breakdown": dims if len(dims) > 1 else "",
            }
        )
    return rows


@data_router.get("/indicator_values")
async def values_table(token: TokenDep, session: SessionDep, format: Format = "json") -> Response:
    """Valeurs saisies, ventilées ou non (sans commentaire, source ni auteur)."""
    return _table(await values_rows(session, token), format, "valeurs")


async def forms_rows(
    session: AsyncSession, token: ApiToken, project_code: str | None = None
) -> list[dict[str, Any]]:
    projects = {p.id: p for p in await _projects(session, token, project_code)}
    forms: list[CollectionForm] = []
    if projects:
        forms = list(
            await session.scalars(
                select(CollectionForm)
                .where(CollectionForm.project_id.in_(list(projects)))
                .order_by(CollectionForm.created_at)
            )
        )
    return [
        {
            "project_code": projects[f.project_id].code,
            "form_id": f.id,
            "title": f.title,
            "status": f.status,
            "version": f.version,
            "submissions_url": (
                f"/api/v1/data/forms/{f.id}/submissions" if token.include_submissions else ""
            ),
        }
        for f in forms
    ]


@data_router.get("/forms")
async def forms_table(token: TokenDep, session: SessionDep, format: Format = "json") -> Response:
    return _table(await forms_rows(session, token), format, "formulaires")


SKIPPED_TYPES = {"photo", "note"}


def _flatten(
    fields: list[dict[str, Any]], answers: dict[str, Any], top: set[str]
) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for field in fields:
        key = field.get("key")
        kind = field.get("type")
        if not key or kind in SKIPPED_TYPES or key in top:
            continue
        value = answers.get(key)
        if kind == "repeat":
            out[f"{key}__nombre"] = len(value) if isinstance(value, list) else 0
        elif kind == "geopoint" and isinstance(value, dict):
            lat, lng = value.get("latitude"), value.get("longitude")
            out[f"{key}__lat"] = round(lat, DECIMALS) if isinstance(lat, int | float) else None
            out[f"{key}__lng"] = round(lng, DECIMALS) if isinstance(lng, int | float) else None
        else:
            out[key] = value
    return out


async def submissions_rows(
    session: AsyncSession, token: ApiToken, form_id: UUID, skip: int = 0
) -> list[dict[str, Any]]:
    """Réponses validées ou à vérifier (pas les rejetées), une colonne par question, sans les
    questions personnelles ni les photos ; positions arrondies à environ 1 km."""
    if not token.include_submissions:
        raise HTTPException(status.HTTP_403_FORBIDDEN, NO_SUBMISSIONS)
    projects = {p.id: p for p in await _projects(session, token)}
    form = await session.get(CollectionForm, form_id)
    if form is None or form.project_id not in projects:
        raise HTTPException(status.HTTP_404_NOT_FOUND, UNKNOWN_PROJECT)
    top, _ = retention.personal_keys(form)
    submissions = await session.scalars(
        select(FormSubmission)
        .where(FormSubmission.form_id == form.id, FormSubmission.review_status != "rejected")
        .order_by(FormSubmission.collected_at, FormSubmission.id)
        .offset(max(skip, 0))
        .limit(PAGE)
    )
    rows: list[dict[str, Any]] = []
    for s in submissions:
        rows.append(
            {
                "submission_id": s.id,
                "project_code": projects[form.project_id].code,
                "collected_at": s.collected_at,
                "form_version": s.form_version,
                "review_status": s.review_status,
                "location": s.location,
                "latitude": round(s.latitude, DECIMALS) if s.latitude is not None else None,
                "longitude": round(s.longitude, DECIMALS) if s.longitude is not None else None,
                **_flatten(form.fields, s.answers or {}, top),
            }
        )
    return rows


@data_router.get("/forms/{form_id}/submissions")
async def submissions_table(
    form_id: UUID,
    token: TokenDep,
    session: SessionDep,
    format: Format = "json",
    skip: int = 0,
) -> Response:
    """Réponses validées ou à vérifier (pas les rejetées), une colonne par question, sans les
    questions personnelles ni les photos ; positions arrondies à environ 1 km."""
    rows = await submissions_rows(session, token, form_id, skip)
    return _table(rows, format, f"reponses-{form_id}")
