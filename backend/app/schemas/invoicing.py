from datetime import date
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
    # Bureaux autres que le siège, un par ligne.
    office_address: str | None = Field(default=None, max_length=2000)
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
    # Informations légales de l'éditeur, reprises par les mentions légales, les CGU et la
    # licence (valeurs de la plateforme seulement : un client ne les remplace pas).
    legal_form: str | None = Field(default=None, max_length=200)
    share_capital: str | None = Field(default=None, max_length=120)
    legal_representative: str | None = Field(default=None, max_length=200)
    privacy_contact: str | None = Field(default=None, max_length=200)
    host: str | None = Field(default=None, max_length=500)
    platform_url: str | None = Field(default=None, max_length=200)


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


class HeadOfficeChange(BaseModel):
    address: str
    until: date


class PublisherOut(BaseModel):
    """Identité de l'éditeur affichée sur le site public : jamais les coordonnées bancaires."""

    company_name: str | None
    legal_form: str | None
    share_capital: str | None
    head_office: str | None
    offices: list[str]
    head_office_history: list[HeadOfficeChange]
    rccm: str | None
    id_nat: str | None
    tax_number: str | None
    phones: str | None
    emails: str | None
    website: str | None
    legal_representative: str | None
    privacy_contact: str | None
    host: str | None
    platform_url: str | None


class PlatformInvoicingOut(BaseModel):
    # Valeurs enregistrées pour la plateforme (seulement celles qui remplacent le code).
    issuer: InvoiceIssuer
    # Valeurs par défaut du code et valeurs appliquées (défaut + plateforme).
    defaults: InvoiceIssuer
    effective: InvoiceIssuer
    has_logo: bool
    head_office_history: list[HeadOfficeChange] = Field(default_factory=list)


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
