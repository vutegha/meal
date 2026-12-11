"""Cartes multicouches : limites administratives de l'organisation et cartes des projets."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import select

from app.api.deps import AnyMember, SessionDep, plan_feature, require_membership
from app.api.forms import all_fields
from app.api.projects import PLANNER_ROLES, Planner, _log
from app.models import CollectionForm, FormSubmission, MapBoundary, Membership, ProjectMap, Role
from app.schemas.form import FormField
from app.schemas.map import (
    BoundaryDetail,
    BoundaryOut,
    BoundaryUpload,
    MapConfig,
    MapIn,
    MapOut,
    MapRender,
    RenderIn,
)
from app.services import geo_formats
from app.services import maps as maps_svc
from app.services import projects as svc

MAX_GEOJSON_MB = 15
MAX_RESPONSES = 20_000

OrgPlanner = Annotated[Membership, Depends(require_membership(*PLANNER_ROLES))]
OrgAdminRole = Annotated[Membership, Depends(require_membership(Role.ADMIN))]

boundaries = APIRouter(prefix="/orgs/{org_id}/map-boundaries", tags=["cartes"])
router = APIRouter(
    prefix="/orgs/{org_id}/projects/{project_id}/maps",
    tags=["cartes"],
    dependencies=[plan_feature("forms")],
)


async def _boundary(session: SessionDep, org_id: UUID, boundary_id: UUID) -> MapBoundary:
    found = await session.scalar(
        select(MapBoundary).where(
            MapBoundary.id == boundary_id, MapBoundary.organization_id == org_id
        )
    )
    if found is None:
        raise svc.not_found("Limites")
    return found


@boundaries.get("", response_model=list[BoundaryOut])
async def list_boundaries(org_id: UUID, _: AnyMember, session: SessionDep) -> list[MapBoundary]:
    return list(
        await session.scalars(
            select(MapBoundary)
            .where(MapBoundary.organization_id == org_id)
            .order_by(MapBoundary.name)
        )
    )


@boundaries.post(
    "",
    response_model=BoundaryUpload,
    status_code=status.HTTP_201_CREATED,
    dependencies=[plan_feature("forms")],
)
async def upload_boundaries(
    org_id: UUID,
    member: OrgPlanner,
    session: SessionDep,
    file: UploadFile,
    name: Annotated[str, Form(min_length=2, max_length=200)],
    source: Annotated[str, Form(max_length=300)] = "",
    others: Annotated[list[UploadFile] | None, File()] = None,
) -> BoundaryUpload:
    """GeoJSON, Shapefile (.zip, ou .shp avec .dbf, .prj et .cpg dans `others`) ou GeoPackage."""
    received: dict[str, bytes] = {}
    for number, upload in enumerate([file, *(others or [])][:6]):
        data = await upload.read(MAX_GEOJSON_MB * 1024 * 1024 + 1)
        if len(data) > MAX_GEOJSON_MB * 1024 * 1024:
            raise HTTPException(
                status.HTTP_413_CONTENT_TOO_LARGE, "Fichier trop lourd (15 Mo au plus)"
            )
        received[upload.filename or f"fichier-{number}"] = data
    try:
        geojson = geo_formats.to_geojson(received)
        features, bbox, warnings = maps_svc.parse_boundaries(geojson)
    except geo_formats.GeoFormatError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    except maps_svc.InvalidBoundary as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    boundary = MapBoundary(
        organization_id=org_id,
        name=name.strip(),
        source=source.strip(),
        features=features,
        feature_count=len(features),
        bbox=bbox,
        created_by=member.user_id,
    )
    session.add(boundary)
    await session.flush()
    _log(session, member, "map_boundary.created", "map_boundary", boundary.id, {"name": name})
    await session.commit()
    await session.refresh(boundary)
    return BoundaryUpload.model_validate(boundary).model_copy(update={"warnings": warnings})


@boundaries.get("/{boundary_id}", response_model=BoundaryDetail)
async def get_boundaries(
    org_id: UUID, boundary_id: UUID, _: AnyMember, session: SessionDep
) -> MapBoundary:
    return await _boundary(session, org_id, boundary_id)


@boundaries.delete("/{boundary_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_boundaries(
    org_id: UUID, boundary_id: UUID, member: OrgAdminRole, session: SessionDep
) -> None:
    boundary = await _boundary(session, org_id, boundary_id)
    _log(
        session,
        member,
        "map_boundary.deleted",
        "map_boundary",
        boundary.id,
        {"name": boundary.name},
    )
    await session.delete(boundary)
    await session.commit()


# --- Cartes des projets ---------------------------------------------------------------------

POSITION_TYPES = {"geopoint"}
CATEGORY_TYPES = {"select", "multiselect", "yesno"}
NUMBER_TYPES = {"number", "integer"}
NAME_TYPES = {"text", "select"}


def _bad(message: str) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, message)


def _check(fields: dict[str, FormField], key: str | None, types: set[str], message: str) -> None:
    if key is not None and (key not in fields or fields[key].type not in types):
        raise _bad(message)


async def _forms(
    session: SessionDep, project_id: UUID, config: MapConfig
) -> dict[UUID, maps_svc.FormInfo]:
    ids = {p.form_id for p in config.points} | {f.form_id for f in config.filters}
    if config.zones:
        ids.add(config.zones.form_id)
    found = {
        f.id: f
        for f in await session.scalars(
            select(CollectionForm).where(
                CollectionForm.id.in_(ids), CollectionForm.project_id == project_id
            )
        )
    }
    if set(found) != ids:
        raise _bad("Formulaire introuvable dans ce projet")
    infos = {
        fid: maps_svc.FormInfo(form.title, {f.key: f for f in all_fields(form)})
        for fid, form in found.items()
    }
    if (z := config.zones) is not None:
        fields = infos[z.form_id].fields
        _check(fields, z.position_key, POSITION_TYPES, "La position doit venir d'une question GPS")
        _check(
            fields,
            z.join_key,
            NAME_TYPES,
            "Le nom de la zone doit venir d'une question texte ou à choix",
        )
        if z.measure in ("sum", "mean"):
            _check(fields, z.value_key, NUMBER_TYPES, "La valeur à calculer doit être un nombre")
        if z.measure == "percent":
            _check(
                fields,
                z.value_key,
                CATEGORY_TYPES,
                "Le pourcentage porte sur une question à choix ou oui / non",
            )
            field = fields[z.value_key or ""]
            if field.type != "yesno" and z.value_option not in field.options:
                raise _bad("Choisissez la réponse dont on calcule le pourcentage")
    for layer in config.points:
        fields = infos[layer.form_id].fields
        _check(
            fields, layer.position_key, POSITION_TYPES, "La position doit venir d'une question GPS"
        )
        _check(
            fields,
            layer.category_key,
            CATEGORY_TYPES,
            "La couleur des points vient d'une question à choix ou oui / non",
        )
    for spec in config.filters:
        _check(
            infos[spec.form_id].fields,
            spec.key,
            CATEGORY_TYPES,
            "Un filtre porte sur une question à choix ou oui / non",
        )
    return infos


async def _render(session: SessionDep, org_id: UUID, project_id: UUID, body: RenderIn) -> MapRender:
    config = body.config
    infos = await _forms(session, project_id, config)
    boundary = None
    if config.boundary_id is not None:
        boundary = await session.scalar(
            select(MapBoundary).where(
                MapBoundary.id == config.boundary_id, MapBoundary.organization_id == org_id
            )
        )
    responses: list[maps_svc.Response] = []
    if infos:
        rows = await session.execute(
            select(
                FormSubmission.form_id,
                FormSubmission.answers,
                FormSubmission.latitude,
                FormSubmission.longitude,
                FormSubmission.collected_at,
            )
            .where(
                FormSubmission.project_id == project_id,
                FormSubmission.form_id.in_(infos),
                FormSubmission.review_status != "rejected",
            )
            .order_by(FormSubmission.collected_at.desc())
            .limit(MAX_RESPONSES)
        )
        responses = [
            maps_svc.Response(
                r.form_id, r.answers or {}, r.latitude, r.longitude, r.collected_at.date()
            )
            for r in rows
        ]
    zones = maps_svc.zones_of(boundary.features) if boundary else []
    result = maps_svc.render(config, body.filters, infos, responses, zones)
    return MapRender(
        boundary=BoundaryDetail.model_validate(boundary) if boundary else None, **result
    )


async def _get_map(session: SessionDep, project_id: UUID, map_id: UUID) -> ProjectMap:
    found = await session.scalar(
        select(ProjectMap).where(ProjectMap.id == map_id, ProjectMap.project_id == project_id)
    )
    if found is None:
        raise svc.not_found("Carte")
    return found


@router.get("", response_model=list[MapOut])
async def list_maps(
    org_id: UUID, project_id: UUID, _: Planner, session: SessionDep
) -> list[ProjectMap]:
    project = await svc.get_project(session, org_id, project_id)
    return list(
        await session.scalars(
            select(ProjectMap)
            .where(ProjectMap.project_id == project.id)
            .order_by(ProjectMap.created_at)
        )
    )


@router.post("/render", response_model=MapRender)
async def render_map(
    org_id: UUID, project_id: UUID, body: RenderIn, _: Planner, session: SessionDep
) -> MapRender:
    project = await svc.get_project(session, org_id, project_id)
    return await _render(session, org_id, project.id, body)


@router.post("", response_model=MapOut, status_code=status.HTTP_201_CREATED)
async def create_map(
    org_id: UUID, project_id: UUID, body: MapIn, member: Planner, session: SessionDep
) -> ProjectMap:
    project = await svc.get_project(session, org_id, project_id)
    await _forms(session, project.id, body.config)
    item = ProjectMap(
        organization_id=org_id,
        project_id=project.id,
        title=body.title,
        description=body.description,
        config=body.config.model_dump(mode="json"),
        created_by=member.user_id,
    )
    session.add(item)
    await session.flush()
    _log(session, member, "map.created", "map", item.id, {"title": item.title})
    await session.commit()
    await session.refresh(item)
    return item


@router.put("/{map_id}", response_model=MapOut)
async def update_map(
    org_id: UUID, project_id: UUID, map_id: UUID, body: MapIn, member: Planner, session: SessionDep
) -> ProjectMap:
    project = await svc.get_project(session, org_id, project_id)
    item = await _get_map(session, project.id, map_id)
    await _forms(session, project.id, body.config)
    item.title, item.description = body.title, body.description
    item.config = body.config.model_dump(mode="json")
    _log(session, member, "map.updated", "map", item.id, {"title": item.title})
    await session.commit()
    await session.refresh(item)
    return item


@router.delete("/{map_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_map(
    org_id: UUID, project_id: UUID, map_id: UUID, member: Planner, session: SessionDep
) -> None:
    project = await svc.get_project(session, org_id, project_id)
    item = await _get_map(session, project.id, map_id)
    _log(session, member, "map.deleted", "map", item.id, {"title": item.title})
    await session.delete(item)
    await session.commit()
