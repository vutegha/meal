"""Études de cas (C4) et bilan d'utilisation d'un espace.

- `GET /public/case-studies` : études publiées (accord écrit de l'organisation), sans compte.
- `GET /public/case-studies/{id}/logo` : logo d'une étude publiée.
- `/admin/showcase/case-studies` : gestion dans le back-office (page « Site public »).
- `GET /orgs/{org_id}/usage-report?months=12` : bilan chiffré de l'espace, pour son
  administrateur ; c'est lui qui décide de le transmettre pour une étude de cas.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response, UploadFile, status
from sqlalchemy import select

from app.api.admin import PlatformAdmin, PlatformOwner
from app.api.deps import OrgAdmin, SessionDep
from app.models import SiteCaseStudy
from app.schemas.case_study import CaseStudyIn, CaseStudyOut, PublicCaseStudy, UsageReportOut
from app.services import audit, invoicing, usage_report

public_router = APIRouter(prefix="/public/case-studies", tags=["site public"])
admin_router = APIRouter(prefix="/admin/showcase/case-studies", tags=["administration"])
org_router = APIRouter(prefix="/orgs/{org_id}/usage-report", tags=["organisations"])


def _out(row: SiteCaseStudy) -> CaseStudyOut:
    return CaseStudyOut.model_validate(
        {
            **{key: getattr(row, key) for key in CaseStudyIn.model_fields},
            "id": row.id,
            "has_logo": row.logo is not None,
            "updated_at": row.updated_at,
        }
    )


def _check(row: SiteCaseStudy) -> None:
    if not row.published:
        return
    if not row.consent:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Une étude de cas ne peut être publiée qu'avec l'accord écrit de l'organisation.",
        )
    if not row.title_fr.strip() or not (row.metrics or row.results_fr.strip()):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Saisissez le titre et au moins un résultat avant de publier.",
        )


def _apply(row: SiteCaseStudy, body: CaseStudyIn) -> None:
    for key, value in body.model_dump().items():
        setattr(row, key, value.strip() if isinstance(value, str) else value)
    if not row.consent:
        row.published = False


async def _get(session: SessionDep, case_id: UUID) -> SiteCaseStudy:
    row = await session.get(SiteCaseStudy, case_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Élément introuvable")
    return row


def _log(session: SessionDep, admin_id: UUID, action: str, case_id: UUID) -> None:
    audit.platform(
        session,
        actor_id=admin_id,
        action=f"showcase.{action}",
        entity_type="showcase",
        entity_id=case_id,
    )


def _logo_url(row: SiteCaseStudy) -> str | None:
    if row.logo is None:
        return None
    return f"/public/case-studies/{row.id}/logo?v={int(row.updated_at.timestamp())}"


# --- Site public --------------------------------------------------------------------------


@public_router.get("", response_model=list[PublicCaseStudy])
async def public_case_studies(session: SessionDep, response: Response) -> list[PublicCaseStudy]:
    rows = await session.scalars(
        select(SiteCaseStudy)
        .where(SiteCaseStudy.published.is_(True), SiteCaseStudy.consent.is_(True))
        .order_by(SiteCaseStudy.position, SiteCaseStudy.created_at)
    )
    response.headers["Cache-Control"] = "public, max-age=300"
    return [
        PublicCaseStudy.model_validate(
            {
                **{
                    key: getattr(row, key)
                    for key in PublicCaseStudy.model_fields
                    if key not in ("id", "logo_url")
                },
                "id": row.id,
                "logo_url": _logo_url(row),
            }
        )
        for row in rows
    ]


@public_router.get("/{case_id}/logo")
async def public_case_logo(case_id: UUID, session: SessionDep) -> Response:
    row = await session.get(SiteCaseStudy, case_id)
    if row is None or not (row.published and row.consent) or row.logo is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Logo introuvable")
    return Response(
        row.logo, media_type="image/png", headers={"Cache-Control": "public, max-age=3600"}
    )


# --- Back-office --------------------------------------------------------------------------


@admin_router.get("", response_model=list[CaseStudyOut])
async def list_case_studies(_: PlatformAdmin, session: SessionDep) -> list[CaseStudyOut]:
    rows = await session.scalars(
        select(SiteCaseStudy).order_by(SiteCaseStudy.position, SiteCaseStudy.created_at)
    )
    return [_out(row) for row in rows]


@admin_router.post("", response_model=CaseStudyOut, status_code=status.HTTP_201_CREATED)
async def create_case_study(
    body: CaseStudyIn, admin: PlatformOwner, session: SessionDep
) -> CaseStudyOut:
    row = SiteCaseStudy()
    _apply(row, body)
    _check(row)
    session.add(row)
    await session.flush()
    _log(session, admin.id, "create_case_study", row.id)
    await session.commit()
    await session.refresh(row)
    return _out(row)


@admin_router.put("/{case_id}", response_model=CaseStudyOut)
async def update_case_study(
    case_id: UUID, body: CaseStudyIn, admin: PlatformOwner, session: SessionDep
) -> CaseStudyOut:
    row = await _get(session, case_id)
    _apply(row, body)
    _check(row)
    _log(session, admin.id, "update_case_study", case_id)
    await session.commit()
    await session.refresh(row)
    return _out(row)


@admin_router.delete("/{case_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_case_study(case_id: UUID, admin: PlatformOwner, session: SessionDep) -> None:
    await session.delete(await _get(session, case_id))
    _log(session, admin.id, "delete_case_study", case_id)
    await session.commit()


@admin_router.get("/{case_id}/logo")
async def admin_case_logo(case_id: UUID, _: PlatformAdmin, session: SessionDep) -> Response:
    row = await _get(session, case_id)
    if row.logo is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Pas de logo")
    return Response(row.logo, media_type="image/png", headers={"Cache-Control": "no-store"})


@admin_router.put("/{case_id}/logo", response_model=CaseStudyOut)
async def upload_case_logo(
    case_id: UUID, file: UploadFile, admin: PlatformOwner, session: SessionDep
) -> CaseStudyOut:
    row = await _get(session, case_id)
    row.logo = invoicing.process_logo(await file.read(invoicing.LOGO_MAX_BYTES + 1))
    _log(session, admin.id, "upload_case_logo", case_id)
    await session.commit()
    await session.refresh(row)
    return _out(row)


@admin_router.delete("/{case_id}/logo", response_model=CaseStudyOut)
async def delete_case_logo(
    case_id: UUID, admin: PlatformOwner, session: SessionDep
) -> CaseStudyOut:
    row = await _get(session, case_id)
    row.logo = None
    _log(session, admin.id, "delete_case_logo", case_id)
    await session.commit()
    await session.refresh(row)
    return _out(row)


# --- Bilan d'utilisation de l'espace ------------------------------------------------------


@org_router.get("", response_model=UsageReportOut)
async def org_usage_report(
    org_id: UUID,
    _: OrgAdmin,
    session: SessionDep,
    months: Annotated[int, Query(ge=1, le=36)] = 12,
) -> UsageReportOut:
    return UsageReportOut.model_validate(await usage_report.build(session, org_id, months))
