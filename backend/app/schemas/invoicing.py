from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field


class InvoiceIssuer(BaseModel):
    """Éditeur de la facture. Un champ vide reprend la valeur du niveau au-dessus."""

    company_name: str | None = Field(default=None, max_length=200)
    document_title: str | None = Field(default=None, max_length=60)
    rccm: str | None = Field(default=None, max_length=80)
    id_nat: str | None = Field(default=None, max_length=80)
    tax_number: str | None = Field(default=None, max_length=80)
    head_office: str | None = Field(default=None, max_length=300)
    office_address: str | None = Field(default=None, max_length=300)
    phones: str | None = Field(default=None, max_length=200)
    emails: str | None = Field(default=None, max_length=200)
    website: str | None = Field(default=None, max_length=200)
    bank_name: str | None = Field(default=None, max_length=120)
    bank_account_name: str | None = Field(default=None, max_length=200)
    bank_account_number: str | None = Field(default=None, max_length=80)
    bank_swift: str | None = Field(default=None, max_length=40)
    # Taux de T.V.A. en pour cent ; les prix de la plateforme s'entendent toutes taxes comprises.
    vat_rate: Decimal | None = Field(default=None, ge=0, le=100, decimal_places=2)
    thanks_note: str | None = Field(default=None, max_length=300)
    footer_note: str | None = Field(default=None, max_length=500)
    signatory_title: str | None = Field(default=None, max_length=120)
    signatory_name: str | None = Field(default=None, max_length=120)
    color: str | None = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")


class InvoiceCustomer(BaseModel):
    """Coordonnées du client imprimées sur ses factures. Nom vide : celui de l'espace."""

    name: str | None = Field(default=None, max_length=200)
    contact: str | None = Field(default=None, max_length=200)
    address: str | None = Field(default=None, max_length=300)
    phone: str | None = Field(default=None, max_length=80)
    email: str | None = Field(default=None, max_length=200)
    rccm: str | None = Field(default=None, max_length=80)
    id_nat: str | None = Field(default=None, max_length=80)
    tax_number: str | None = Field(default=None, max_length=80)


class PlatformInvoicingOut(BaseModel):
    # Valeurs enregistrées pour la plateforme (seulement celles qui remplacent le code).
    issuer: InvoiceIssuer
    # Valeurs par défaut du code et valeurs appliquées (défaut + plateforme).
    defaults: InvoiceIssuer
    effective: InvoiceIssuer
    has_logo: bool


class OrgInvoicingOut(BaseModel):
    organization_id: UUID
    organization_name: str
    # Remplacements propres à ce client, puis valeurs de la plateforme qu'ils remplacent.
    issuer: InvoiceIssuer
    platform: InvoiceIssuer
    effective: InvoiceIssuer
    customer: InvoiceCustomer
    has_logo: bool
    platform_has_logo: bool


class OrgInvoicingIn(BaseModel):
    issuer: InvoiceIssuer = Field(default_factory=InvoiceIssuer)
    customer: InvoiceCustomer = Field(default_factory=InvoiceCustomer)
