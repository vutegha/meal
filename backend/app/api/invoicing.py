"""Paramètres des factures : éditeur de la plateforme, valeurs propres à chaque client.

Le back-office règle tout (valeurs de la plateforme, remplacements par client, coordonnées du
client, logos) ; l'administrateur d'un espace ne règle que les coordonnées de son organisation
imprimées dans le bloc « Client ». Voir `app/services/invoicing.py`.
"""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Response, UploadFile, status

from app.api.admin import PlatformAdmin, PlatformOwner
from app.api.deps import OrgAdmin, SessionDep
from app.models import InvoiceSettings, Organization, Payment, PaymentStatus
from app.schemas.invoicing import (
    HeadOfficeChange,
    InvoiceCustomer,
    InvoiceIssuer,
    OrgInvoicingIn,
    OrgInvoicingOut,
    PlatformInvoicingOut,
    PublisherOut,
)
from app.services import audit
from app.services import invoicing as svc

router = APIRouter(tags=["facturation"])
ADMIN = "/admin/invoicing"


async def _platform_out(session: SessionDep) -> PlatformInvoicingOut:
    row = await svc.settings_row(session, None)
    stored = svc.stored_issuer(row)
    return PlatformInvoicingOut(
        issuer=stored,
        defaults=svc.DEFAULT_ISSUER,
        effective=svc.merge(svc.DEFAULT_ISSUER, stored),
        has_logo=bool(row and row.logo),
        head_office_history=_history(row),
    )


def _history(row: InvoiceSettings | None) -> list[HeadOfficeChange]:
    return [
        HeadOfficeChange.model_validate(item) for item in (row.head_office_history if row else [])
    ]


async def _organization(session: SessionDep, org_id: UUID) -> Organization:
    organization = await session.get(Organization, org_id)
    if organization is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Organisation introuvable")
    return organization


async def _org_out(session: SessionDep, organization: Organization) -> OrgInvoicingOut:
    platform_row = await svc.settings_row(session, None)
    row = await svc.settings_row(session, organization.id)
    platform = svc.merge(svc.DEFAULT_ISSUER, svc.stored_issuer(platform_row))
    own = svc.stored_issuer(row)
    return OrgInvoicingOut(
        organization_id=organization.id,
        organization_name=organization.name,
        issuer=own,
        platform=platform,
        effective=svc.merge(platform, own),
        customer=svc.stored_customer(row),
        has_logo=bool(row and row.logo),
        platform_has_logo=bool(platform_row and platform_row.logo),
    )


def _dump(model: InvoiceIssuer | InvoiceCustomer) -> dict[str, object]:
    return svc.clean(model.model_dump())


async def _read_logo(file: UploadFile) -> bytes:
    data = await file.read(svc.LOGO_MAX_BYTES + 1)
    return svc.process_logo(data)


def _png(data: bytes) -> Response:
    return Response(data, media_type="image/png", headers={"Cache-Control": "no-store"})


# --- Back-office : valeurs de la plateforme --------------------------------------------


@router.get(ADMIN, response_model=PlatformInvoicingOut)
async def get_platform(_: PlatformAdmin, session: SessionDep) -> PlatformInvoicingOut:
    return await _platform_out(session)


@router.put(ADMIN, response_model=PlatformInvoicingOut)
async def update_platform(
    body: InvoiceIssuer, admin: PlatformOwner, session: SessionDep
) -> PlatformInvoicingOut:
    """Remplace les valeurs de la plateforme ; un champ vide revient à la valeur par défaut."""
    row = await svc.settings_row(session, None, create=True)
    assert row is not None
    before = svc.merge(svc.DEFAULT_ISSUER, svc.stored_issuer(row)).head_office
    row.issuer = _dump(body)
    after = svc.merge(svc.DEFAULT_ISSUER, svc.stored_issuer(row)).head_office
    if before and before != after:
        # L'ancienne adresse reste citée dans les mentions légales, datée du changement.
        today = datetime.now(UTC).date().isoformat()
        row.head_office_history = [
            *(row.head_office_history or []),
            {"address": before, "until": today},
        ]
    audit.platform(
        session,
        actor_id=admin.id,
        action="invoicing.platform_updated",
        entity_type="invoice_settings",
        data={"issuer": row.issuer},
    )
    await session.commit()
    return await _platform_out(session)


# --- Site public : identité de l'éditeur ------------------------------------------------


@router.get("/legal/publisher", response_model=PublisherOut)
async def publisher(session: SessionDep) -> PublisherOut:
    """Éditeur de la plateforme, pour les mentions légales, CGU et licence (sans connexion).

    Valeurs de la plateforme seulement, sans coordonnées bancaires ni remplacement par client.
    """
    row = await svc.settings_row(session, None)
    issuer = svc.merge(svc.DEFAULT_ISSUER, svc.stored_issuer(row))
    return PublisherOut(
        company_name=issuer.company_name,
        legal_form=issuer.legal_form,
        share_capital=issuer.share_capital,
        head_office=issuer.head_office,
        offices=svc.offices(issuer),
        head_office_history=_history(row),
        rccm=issuer.rccm,
        id_nat=issuer.id_nat,
        tax_number=issuer.tax_number,
        phones=issuer.phones,
        emails=issuer.emails,
        website=issuer.website,
        legal_representative=issuer.legal_representative,
        privacy_contact=issuer.privacy_contact,
        host=issuer.host,
        platform_url=issuer.platform_url,
    )


@router.get(f"{ADMIN}/logo")
async def platform_logo(_: PlatformAdmin, session: SessionDep) -> Response:
    row = await svc.settings_row(session, None)
    return _png(row.logo if row and row.logo else svc.default_logo())


@router.put(f"{ADMIN}/logo", response_model=PlatformInvoicingOut)
async def upload_platform_logo(
    file: UploadFile, admin: PlatformOwner, session: SessionDep
) -> PlatformInvoicingOut:
    logo = await _read_logo(file)
    row = await svc.settings_row(session, None, create=True)
    assert row is not None
    row.logo, row.logo_type = logo, "image/png"
    audit.platform(
        session,
        actor_id=admin.id,
        action="invoicing.upload_platform_logo",
        entity_type="invoicing",
    )
    await session.commit()
    return await _platform_out(session)


@router.delete(f"{ADMIN}/logo", response_model=PlatformInvoicingOut)
async def delete_platform_logo(admin: PlatformOwner, session: SessionDep) -> PlatformInvoicingOut:
    """Revient au logo par défaut."""
    row = await svc.settings_row(session, None)
    if row is not None:
        row.logo, row.logo_type = None, ""
        audit.platform(
            session,
            actor_id=admin.id,
            action="invoicing.delete_platform_logo",
            entity_type="invoicing",
        )
        await session.commit()
    return await _platform_out(session)


# --- Back-office : valeurs propres à un client -----------------------------------------


@router.get(f"{ADMIN}/orgs/{{org_id}}", response_model=OrgInvoicingOut)
async def get_org(org_id: UUID, _: PlatformAdmin, session: SessionDep) -> OrgInvoicingOut:
    return await _org_out(session, await _organization(session, org_id))


@router.put(f"{ADMIN}/orgs/{{org_id}}", response_model=OrgInvoicingOut)
async def update_org(
    org_id: UUID, body: OrgInvoicingIn, admin: PlatformOwner, session: SessionDep
) -> OrgInvoicingOut:
    organization = await _organization(session, org_id)
    row = await svc.settings_row(session, org_id, create=True)
    assert row is not None
    row.issuer, row.customer = _dump(body.issuer), _dump(body.customer)
    audit.record(
        session,
        organization_id=org_id,
        actor_id=admin.id,
        action="invoicing.updated",
        entity_type="invoice_settings",
        entity_id=row.id,
        data={"by": "platform", "issuer": sorted(row.issuer), "customer": sorted(row.customer)},
    )
    audit.platform(
        session,
        actor_id=admin.id,
        organization_id=org_id,
        action="invoicing.org_updated",
        entity_type="invoice_settings",
        entity_id=row.id,
        data={"issuer": row.issuer, "customer": row.customer},
    )
    await session.commit()
    return await _org_out(session, organization)


@router.get(f"{ADMIN}/orgs/{{org_id}}/logo")
async def org_logo(org_id: UUID, _: PlatformAdmin, session: SessionDep) -> Response:
    row = await svc.settings_row(session, org_id)
    if row is None or row.logo is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Pas de logo propre à ce client")
    return _png(row.logo)


@router.put(f"{ADMIN}/orgs/{{org_id}}/logo", response_model=OrgInvoicingOut)
async def upload_org_logo(
    org_id: UUID, file: UploadFile, admin: PlatformOwner, session: SessionDep
) -> OrgInvoicingOut:
    organization = await _organization(session, org_id)
    logo = await _read_logo(file)
    row = await svc.settings_row(session, org_id, create=True)
    assert row is not None
    row.logo, row.logo_type = logo, "image/png"
    audit.platform(
        session,
        actor_id=admin.id,
        action="invoicing.upload_org_logo",
        entity_type="invoicing",
        organization_id=org_id,
    )
    await session.commit()
    return await _org_out(session, organization)


@router.delete(f"{ADMIN}/orgs/{{org_id}}/logo", response_model=OrgInvoicingOut)
async def delete_org_logo(
    org_id: UUID, admin: PlatformOwner, session: SessionDep
) -> OrgInvoicingOut:
    """Revient au logo de la plateforme."""
    organization = await _organization(session, org_id)
    row = await svc.settings_row(session, org_id)
    if row is not None:
        row.logo, row.logo_type = None, ""
        audit.platform(
            session,
            actor_id=admin.id,
            action="invoicing.delete_org_logo",
            entity_type="invoicing",
            organization_id=org_id,
        )
        await session.commit()
    return await _org_out(session, organization)


@router.get(f"{ADMIN}/preview.pdf")
async def preview(
    _: PlatformAdmin,
    session: SessionDep,
    organization_id: UUID | None = None,
) -> Response:
    """Facture d'exemple avec les valeurs appliquées (à un client, ou à la plateforme)."""
    if organization_id is not None:
        organization = await _organization(session, organization_id)
    else:
        organization = Organization(id=UUID(int=0), name="Client exemple", default_language="fr")
    now = datetime.now(UTC)
    sample = Payment(
        organization_id=organization.id,
        plan="team",
        addon=None,
        cycle="annual",
        amount=Decimal("1188.00"),
        currency="USD",
        credits=0,
        description="",
        provider="exemple",
        reference="EXEMPLE",
        status=PaymentStatus.PAID,
        method="bank_transfer",
        receipt_number="EXEMPLE-0001",
        paid_at=now,
        created_at=now,
        note="",
    )
    content = await svc.pdf(session, sample, organization)
    return Response(
        content,
        media_type="application/pdf",
        headers={"Content-Disposition": 'inline; filename="facture-exemple.pdf"'},
    )


# --- Espace client : ses coordonnées de facturation ------------------------------------


@router.get("/orgs/{org_id}/billing/invoice-details", response_model=InvoiceCustomer)
async def get_customer(org_id: UUID, _: OrgAdmin, session: SessionDep) -> InvoiceCustomer:
    return svc.stored_customer(await svc.settings_row(session, org_id))


@router.put("/orgs/{org_id}/billing/invoice-details", response_model=InvoiceCustomer)
async def update_customer(
    org_id: UUID, body: InvoiceCustomer, admin: OrgAdmin, session: SessionDep
) -> InvoiceCustomer:
    """Coordonnées imprimées dans le bloc « Client » des factures de l'espace."""
    row: InvoiceSettings | None = await svc.settings_row(session, org_id, create=True)
    assert row is not None
    row.customer = _dump(body)
    audit.record(
        session,
        organization_id=org_id,
        actor_id=admin.user_id,
        action="invoicing.updated",
        entity_type="invoice_settings",
        entity_id=row.id,
        data={"by": "organization", "customer": sorted(row.customer)},
    )
    await session.commit()
    return svc.stored_customer(row)
