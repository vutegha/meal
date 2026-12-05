"""Services de conseil de l'éditeur : demandes reçues par le site public.

- `POST /public/service-requests` : formulaire « Demander un devis » du site, sans compte.
  Limité par adresse IP ; un champ caché écarte les robots. L'équipe est prévenue par e-mail
  (SERVICES_CONTACT_EMAIL) quand SMTP est configuré ; la demande reste de toute façon dans le
  back-office.
- `/admin/service-requests` : suivi des demandes, réservé à l'équipe de la plateforme.
"""

import logging
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request, Response, status
from sqlalchemy import func, select

from app.api.admin import PlatformAdmin, PlatformOwner
from app.api.deps import SessionDep
from app.core.config import get_settings
from app.models import REQUEST_STATUSES, ServiceRequest
from app.schemas.services import (
    RequestStatus,
    ServiceRequestCreated,
    ServiceRequestIn,
    ServiceRequestList,
    ServiceRequestOut,
    ServiceRequestUpdate,
)
from app.services import audit, mailer, ratelimit

logger = logging.getLogger(__name__)

public_router = APIRouter(prefix="/public", tags=["site public"])
admin_router = APIRouter(prefix="/admin/service-requests", tags=["administration"])

SERVICE_LABELS = {
    "meal_system": "Mise en place d'un dispositif MEAL",
    "proposal_writing": "Rédaction de projets",
    "evaluation": "Évaluation de projets et programmes",
    "impact_study": "Étude d'impact",
    "change_management": "Accompagnement au changement",
    "training": "Formation et renforcement des capacités",
    "consulting": "Conseil et accompagnement",
    "other": "Autre demande",
}


@public_router.post(
    "/service-requests",
    response_model=ServiceRequestCreated,
    status_code=status.HTTP_201_CREATED,
)
async def create_service_request(
    body: ServiceRequestIn, request: Request, session: SessionDep
) -> ServiceRequestCreated:
    if not body.consent:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Acceptez que vos coordonnées servent à vous répondre.",
        )
    # Un robot a rempli le champ caché : on fait comme si tout allait bien, sans rien garder.
    if body.website.strip():
        return ServiceRequestCreated(id=None)
    settings = get_settings()
    key = f"services:{request.client.host if request.client else 'inconnue'}"
    if await ratelimit.failures(key) >= settings.services_requests_per_hour:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Trop de demandes envoyées. Réessayez plus tard ou écrivez-nous par e-mail.",
        )
    await ratelimit.add_failure(key, window_seconds=3600)

    entry = ServiceRequest(
        service=body.service,
        full_name=body.full_name.strip(),
        organization=body.organization.strip(),
        email=str(body.email).lower(),
        phone=body.phone.strip(),
        country=body.country.strip(),
        message=body.message.strip(),
        language=body.language,
    )
    session.add(entry)
    await session.commit()

    lines = [
        f"Service : {SERVICE_LABELS[entry.service]}",
        f"Nom : {entry.full_name}",
        f"Organisation : {entry.organization or '-'}",
        f"E-mail : {entry.email}",
        f"Téléphone : {entry.phone or '-'}",
        f"Pays : {entry.country or '-'}",
        f"Langue : {entry.language}",
        "",
        entry.message,
        "",
        "Suivi : " + settings.public_url.rstrip("/") + "/back-office/demandes",
    ]
    await mailer.send(
        settings.services_contact_email,
        f"Trasséo : demande de devis ({SERVICE_LABELS[entry.service]})",
        "\n".join(lines),
    )
    return ServiceRequestCreated(id=entry.id)


@admin_router.get("", response_model=ServiceRequestList)
async def list_service_requests(
    _: PlatformAdmin,
    session: SessionDep,
    status_filter: Annotated[RequestStatus | None, Query(alias="status")] = None,
) -> ServiceRequestList:
    query = select(ServiceRequest).order_by(ServiceRequest.created_at.desc()).limit(500)
    if status_filter:
        query = query.where(ServiceRequest.status == status_filter)
    items = [ServiceRequestOut.model_validate(r) for r in await session.scalars(query)]
    counts = {s: 0 for s in REQUEST_STATUSES}
    for value, count in (
        await session.execute(
            select(ServiceRequest.status, func.count()).group_by(ServiceRequest.status)
        )
    ).all():
        counts[value] = count
    return ServiceRequestList(items=items, counts=counts)


async def _get(session: SessionDep, request_id: UUID) -> ServiceRequest:
    entry = await session.get(ServiceRequest, request_id)
    if entry is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Demande introuvable")
    return entry


@admin_router.patch("/{request_id}", response_model=ServiceRequestOut)
async def update_service_request(
    request_id: UUID, body: ServiceRequestUpdate, admin: PlatformAdmin, session: SessionDep
) -> ServiceRequestOut:
    entry = await _get(session, request_id)
    if body.status is not None:
        entry.status = body.status
    if body.note is not None:
        entry.note = body.note
    entry.updated_at = datetime.now(UTC)
    audit.platform(
        session,
        actor_id=admin.id,
        action="service_request.update_service_request",
        entity_type="service_request",
        entity_id=request_id,
        data=body.model_dump(exclude_none=True),
    )
    await session.commit()
    await session.refresh(entry)
    return ServiceRequestOut.model_validate(entry)


@admin_router.delete("/{request_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_service_request(
    request_id: UUID, admin: PlatformOwner, session: SessionDep
) -> Response:
    """Effacement à la demande de la personne (droit à l'effacement) ou d'une demande inutile."""
    await session.delete(await _get(session, request_id))
    audit.platform(
        session,
        actor_id=admin.id,
        action="service_request.delete_service_request",
        entity_type="service_request",
        entity_id=request_id,
    )
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
