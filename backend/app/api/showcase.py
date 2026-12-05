"""Vitrine du site public : organisations de référence et avis d'experts.

- `GET /public/showcase` : lignes publiées, dans l'ordre choisi, pour l'accueil (sans compte).
- `GET /public/references/{id}/logo`, `GET /public/testimonials/{id}/photo` : images publiées.
- `/admin/showcase` : gestion dans le back-office, réservée à l'équipe de la plateforme.

Un avis n'est publié qu'avec l'accord écrit de la personne (`consent`) et une citation.
"""

from typing import TypeVar
from uuid import UUID

from fastapi import APIRouter, HTTPException, Response, UploadFile, status
from sqlalchemy import select

from app.api.admin import PlatformAdmin, PlatformOwner
from app.api.deps import SessionDep
from app.core.db import Base
from app.models import SiteReference, SiteTestimonial
from app.schemas.showcase import (
    PublicReference,
    PublicTestimonial,
    ReferenceIn,
    ReferenceOut,
    ShowcaseAdminOut,
    ShowcaseOut,
    TestimonialIn,
    TestimonialOut,
)
from app.services import audit, invoicing

public_router = APIRouter(prefix="/public", tags=["site public"])
admin_router = APIRouter(prefix="/admin/showcase", tags=["administration"])

Row = TypeVar("Row", bound=Base)
CACHE = "public, max-age=3600"


def _version(row: SiteReference | SiteTestimonial) -> int:
    return int(row.updated_at.timestamp())


def _reference_out(row: SiteReference) -> ReferenceOut:
    return ReferenceOut(
        id=row.id,
        name=row.name,
        website=row.website,
        position=row.position,
        published=row.published,
        has_logo=row.logo is not None,
        updated_at=row.updated_at,
    )


def _testimonial_out(row: SiteTestimonial) -> TestimonialOut:
    return TestimonialOut(
        id=row.id,
        author_name=row.author_name,
        role_fr=row.role_fr,
        role_en=row.role_en,
        organization=row.organization,
        quote_fr=row.quote_fr,
        quote_en=row.quote_en,
        consent=row.consent,
        position=row.position,
        published=row.published,
        has_photo=row.photo is not None,
        updated_at=row.updated_at,
    )


def _check_testimonial(row: SiteTestimonial) -> None:
    if row.published and not row.consent:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Un avis ne peut être publié qu'avec l'accord écrit de la personne.",
        )
    if row.published and not row.quote_fr.strip():
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Saisissez la citation en français."
        )


async def _get(session: SessionDep, model: type[Row], row_id: UUID) -> Row:
    row = await session.get(model, row_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Élément introuvable")
    return row


def _png(data: bytes) -> Response:
    return Response(data, media_type="image/png", headers={"Cache-Control": CACHE})


async def _image(file: UploadFile) -> bytes:
    return invoicing.process_logo(await file.read(invoicing.LOGO_MAX_BYTES + 1))


# --- Site public --------------------------------------------------------------------------


@public_router.get("/showcase", response_model=ShowcaseOut)
async def showcase(session: SessionDep, response: Response) -> ShowcaseOut:
    references = (
        await session.scalars(
            select(SiteReference)
            .where(SiteReference.published.is_(True))
            .order_by(SiteReference.position, SiteReference.name)
        )
    ).all()
    testimonials = (
        await session.scalars(
            select(SiteTestimonial)
            .where(SiteTestimonial.published.is_(True), SiteTestimonial.consent.is_(True))
            .order_by(SiteTestimonial.position, SiteTestimonial.created_at)
        )
    ).all()
    response.headers["Cache-Control"] = "public, max-age=300"
    return ShowcaseOut(
        references=[
            PublicReference(
                id=row.id,
                name=row.name,
                website=row.website,
                logo_url=f"/public/references/{row.id}/logo?v={_version(row)}"
                if row.logo
                else None,
            )
            for row in references
        ],
        testimonials=[
            PublicTestimonial(
                id=row.id,
                author_name=row.author_name,
                role_fr=row.role_fr,
                role_en=row.role_en,
                organization=row.organization,
                quote_fr=row.quote_fr,
                quote_en=row.quote_en,
                photo_url=f"/public/testimonials/{row.id}/photo?v={_version(row)}"
                if row.photo
                else None,
            )
            for row in testimonials
        ],
    )


@public_router.get("/references/{reference_id}/logo")
async def public_logo(reference_id: UUID, session: SessionDep) -> Response:
    row = await session.get(SiteReference, reference_id)
    if row is None or not row.published or row.logo is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Logo introuvable")
    return _png(row.logo)


@public_router.get("/testimonials/{testimonial_id}/photo")
async def public_photo(testimonial_id: UUID, session: SessionDep) -> Response:
    row = await session.get(SiteTestimonial, testimonial_id)
    if row is None or not (row.published and row.consent) or row.photo is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Photo introuvable")
    return _png(row.photo)


# --- Back-office --------------------------------------------------------------------------


@admin_router.get("", response_model=ShowcaseAdminOut)
async def list_showcase(_: PlatformAdmin, session: SessionDep) -> ShowcaseAdminOut:
    references = await session.scalars(
        select(SiteReference).order_by(SiteReference.position, SiteReference.name)
    )
    testimonials = await session.scalars(
        select(SiteTestimonial).order_by(SiteTestimonial.position, SiteTestimonial.created_at)
    )
    return ShowcaseAdminOut(
        references=[_reference_out(row) for row in references],
        testimonials=[_testimonial_out(row) for row in testimonials],
    )


@admin_router.post("/references", response_model=ReferenceOut, status_code=status.HTTP_201_CREATED)
async def create_reference(
    body: ReferenceIn, admin: PlatformOwner, session: SessionDep
) -> ReferenceOut:
    row = SiteReference(**body.model_dump())
    row.name = row.name.strip()
    row.website = row.website.strip()
    session.add(row)
    await session.flush()
    audit.platform(
        session,
        actor_id=admin.id,
        action="showcase.create_reference",
        entity_type="showcase",
        entity_id=row.id,
        data={"name": row.name},
    )
    await session.commit()
    await session.refresh(row)
    return _reference_out(row)


@admin_router.put("/references/{reference_id}", response_model=ReferenceOut)
async def update_reference(
    reference_id: UUID, body: ReferenceIn, admin: PlatformOwner, session: SessionDep
) -> ReferenceOut:
    row = await _get(session, SiteReference, reference_id)
    for key, value in body.model_dump().items():
        setattr(row, key, value.strip() if isinstance(value, str) else value)
    audit.platform(
        session,
        actor_id=admin.id,
        action="showcase.update_reference",
        entity_type="showcase",
        entity_id=reference_id,
    )
    await session.commit()
    await session.refresh(row)
    return _reference_out(row)


@admin_router.delete("/references/{reference_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_reference(reference_id: UUID, admin: PlatformOwner, session: SessionDep) -> None:
    await session.delete(await _get(session, SiteReference, reference_id))
    audit.platform(
        session,
        actor_id=admin.id,
        action="showcase.delete_reference",
        entity_type="showcase",
        entity_id=reference_id,
    )
    await session.commit()


@admin_router.get("/references/{reference_id}/logo")
async def admin_logo(reference_id: UUID, _: PlatformAdmin, session: SessionDep) -> Response:
    row = await _get(session, SiteReference, reference_id)
    if row.logo is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Pas de logo")
    return Response(row.logo, media_type="image/png", headers={"Cache-Control": "no-store"})


@admin_router.put("/references/{reference_id}/logo", response_model=ReferenceOut)
async def upload_logo(
    reference_id: UUID, file: UploadFile, admin: PlatformOwner, session: SessionDep
) -> ReferenceOut:
    row = await _get(session, SiteReference, reference_id)
    row.logo = await _image(file)
    audit.platform(
        session,
        actor_id=admin.id,
        action="showcase.upload_logo",
        entity_type="showcase",
        entity_id=reference_id,
    )
    await session.commit()
    await session.refresh(row)
    return _reference_out(row)


@admin_router.delete("/references/{reference_id}/logo", response_model=ReferenceOut)
async def delete_logo(
    reference_id: UUID, admin: PlatformOwner, session: SessionDep
) -> ReferenceOut:
    row = await _get(session, SiteReference, reference_id)
    row.logo = None
    audit.platform(
        session,
        actor_id=admin.id,
        action="showcase.delete_logo",
        entity_type="showcase",
        entity_id=reference_id,
    )
    await session.commit()
    await session.refresh(row)
    return _reference_out(row)


@admin_router.post(
    "/testimonials", response_model=TestimonialOut, status_code=status.HTTP_201_CREATED
)
async def create_testimonial(
    body: TestimonialIn, admin: PlatformOwner, session: SessionDep
) -> TestimonialOut:
    row = SiteTestimonial(
        **{k: v.strip() if isinstance(v, str) else v for k, v in body.model_dump().items()}
    )
    _check_testimonial(row)
    session.add(row)
    await session.flush()
    audit.platform(
        session,
        actor_id=admin.id,
        action="showcase.create_testimonial",
        entity_type="showcase",
        entity_id=row.id,
        data={"name": row.author_name},
    )
    await session.commit()
    await session.refresh(row)
    return _testimonial_out(row)


@admin_router.put("/testimonials/{testimonial_id}", response_model=TestimonialOut)
async def update_testimonial(
    testimonial_id: UUID, body: TestimonialIn, admin: PlatformOwner, session: SessionDep
) -> TestimonialOut:
    row = await _get(session, SiteTestimonial, testimonial_id)
    for key, value in body.model_dump().items():
        setattr(row, key, value.strip() if isinstance(value, str) else value)
    _check_testimonial(row)
    audit.platform(
        session,
        actor_id=admin.id,
        action="showcase.update_testimonial",
        entity_type="showcase",
        entity_id=testimonial_id,
    )
    await session.commit()
    await session.refresh(row)
    return _testimonial_out(row)


@admin_router.delete("/testimonials/{testimonial_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_testimonial(
    testimonial_id: UUID, admin: PlatformOwner, session: SessionDep
) -> None:
    await session.delete(await _get(session, SiteTestimonial, testimonial_id))
    audit.platform(
        session,
        actor_id=admin.id,
        action="showcase.delete_testimonial",
        entity_type="showcase",
        entity_id=testimonial_id,
    )
    await session.commit()


@admin_router.get("/testimonials/{testimonial_id}/photo")
async def admin_photo(testimonial_id: UUID, _: PlatformAdmin, session: SessionDep) -> Response:
    row = await _get(session, SiteTestimonial, testimonial_id)
    if row.photo is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Pas de photo")
    return Response(row.photo, media_type="image/png", headers={"Cache-Control": "no-store"})


@admin_router.put("/testimonials/{testimonial_id}/photo", response_model=TestimonialOut)
async def upload_photo(
    testimonial_id: UUID, file: UploadFile, admin: PlatformOwner, session: SessionDep
) -> TestimonialOut:
    row = await _get(session, SiteTestimonial, testimonial_id)
    row.photo = await _image(file)
    audit.platform(
        session,
        actor_id=admin.id,
        action="showcase.upload_photo",
        entity_type="showcase",
        entity_id=testimonial_id,
    )
    await session.commit()
    await session.refresh(row)
    return _testimonial_out(row)


@admin_router.delete("/testimonials/{testimonial_id}/photo", response_model=TestimonialOut)
async def delete_photo(
    testimonial_id: UUID, admin: PlatformOwner, session: SessionDep
) -> TestimonialOut:
    row = await _get(session, SiteTestimonial, testimonial_id)
    row.photo = None
    audit.platform(
        session,
        actor_id=admin.id,
        action="showcase.delete_photo",
        entity_type="showcase",
        entity_id=testimonial_id,
    )
    await session.commit()
    await session.refresh(row)
    return _testimonial_out(row)
