# PyMuPDF n'annote pas les types de son API Story/DocumentWriter.
# mypy: disable-error-code="no-untyped-call"
"""Factures PDF des paiements, avec les informations d'éditeur paramétrées au back-office.

Trois niveaux, du plus général au plus précis : les valeurs par défaut ci-dessous (celles de la
facture modèle de LED Initiatives), les valeurs enregistrées pour la plateforme, puis celles
d'un client. Un champ laissé vide à un niveau reprend la valeur du niveau au-dessus. Le client
renseigne aussi ses propres coordonnées (bloc « Client »), modifiables par l'administrateur de
son espace ou par l'équipe de la plateforme.

Un paiement encaissé ou remboursé donne une facture numérotée (numéro de reçu) ; un virement
annoncé et pas encore reçu donne une facture pro forma, pour payer avec les coordonnées
bancaires qu'elle porte.
"""

import asyncio
import html
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from functools import cache
from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.documents import filetypes
from app.models import InvoiceSettings, Organization, Payment, PaymentStatus, User
from app.schemas.invoicing import InvoiceCustomer, InvoiceIssuer
from app.services.receipts import ADDON_NAMES, CYCLE_NAMES, METHOD_NAMES, PLAN_NAMES

# Valeurs de la facture modèle de l'éditeur. Pas d'adresse personnelle ici.
DEFAULT_ISSUER = InvoiceIssuer(
    company_name="LED Initiatives SARL",
    document_title="FACTURE",
    rccm="20-B-00343",
    id_nat="01-932-N59916D",
    tax_number="A2032445P",
    head_office="Kinshasa, République Démocratique du Congo",
    office_address=(
        "Nord-Kivu, Goma, Commune de Goma, Q. Le Volcan, Av. du Port, n° 12, "
        "Complexe VISSO, 2e niveau, République Démocratique du Congo"
    ),
    phones="+243 992 405 948 ; +243 816 005 404",
    emails="info@ledinitiatives.com",
    website="www.ledinitiatives.com",
    bank_name="RAWBANK",
    bank_account_name="LEADERSHIP ENTREPRENEURIAT ET DEVELOPPEMENT SARL",
    bank_account_number="01067212001-07",
    bank_swift="RAWBCDKI",
    vat_rate=Decimal("0"),
    thanks_note="Nous vous remercions de votre confiance.",
    footer_note="",
    signatory_title="Admin & Fin",
    signatory_name="",
    color="#0F5F58",
    legal_form="société à responsabilité limitée de droit congolais",
    platform_url="www.traceo.com",
)
# Champs propres au site public, sans effet sur une facture.
LEGAL_FIELDS = (
    "legal_form",
    "share_capital",
    "legal_representative",
    "privacy_contact",
    "host",
    "platform_url",
)
DEFAULT_LOGO = Path(__file__).resolve().parent.parent / "documents" / "assets" / "logo-ledinx.png"
LOGO_MAX_BYTES = 2 * 1024 * 1024
LOGO_MAX_SIDE = 800


@cache
def default_logo() -> bytes:
    return DEFAULT_LOGO.read_bytes()


# --- Lecture et fusion des niveaux -------------------------------------------------------


def clean(values: dict[str, Any]) -> dict[str, Any]:
    """Garde les seules valeurs renseignées : un champ vide renvoie au niveau au-dessus."""
    out: dict[str, Any] = {}
    for key, value in values.items():
        if value is None:
            continue
        if isinstance(value, str):
            value = value.strip()
            if not value:
                continue
        out[key] = str(value) if isinstance(value, Decimal) else value
    return out


def merge(*levels: InvoiceIssuer | dict[str, Any]) -> InvoiceIssuer:
    values: dict[str, Any] = {}
    for level in levels:
        data = level.model_dump() if isinstance(level, InvoiceIssuer) else level
        values.update(clean(data))
    return InvoiceIssuer.model_validate(values)


async def settings_row(
    session: AsyncSession, organization_id: UUID | None, *, create: bool = False
) -> InvoiceSettings | None:
    where = (
        InvoiceSettings.organization_id.is_(None)
        if organization_id is None
        else InvoiceSettings.organization_id == organization_id
    )
    row = await session.scalar(select(InvoiceSettings).where(where))
    if row is None and create:
        row = InvoiceSettings(organization_id=organization_id, issuer={}, customer={})
        session.add(row)
        await session.flush()
    return row


def offices(issuer: InvoiceIssuer) -> list[str]:
    """Bureaux autres que le siège : un par ligne non vide."""
    text = issuer.office_address or ""
    return [line.strip(" ;\t") for line in text.splitlines() if line.strip(" ;\t")]


def stored_issuer(row: InvoiceSettings | None) -> InvoiceIssuer:
    return InvoiceIssuer.model_validate(clean(row.issuer)) if row else InvoiceIssuer()


def stored_customer(row: InvoiceSettings | None) -> InvoiceCustomer:
    return InvoiceCustomer.model_validate(clean(row.customer)) if row else InvoiceCustomer()


def process_logo(data: bytes) -> bytes:
    """PNG ou JPEG lisible, réduit et réencodé en PNG : aucune métadonnée ne passe."""
    if len(data) > LOGO_MAX_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "Logo trop lourd (2 Mo au plus)")
    try:
        image = filetypes.open_image(data)
        if image.format not in ("PNG", "JPEG"):
            raise ValueError(image.format)
        image.load()
    except Exception as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Le logo doit être une image PNG ou JPEG"
        ) from exc
    image = image.convert("RGBA")
    image.thumbnail((LOGO_MAX_SIDE, LOGO_MAX_SIDE))
    buffer = BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


# --- Contenu de la facture ---------------------------------------------------------------

LABELS = {
    "fr": {
        "pro_forma": "PRO FORMA",
        "number": "N°",
        "date": "Date",
        "status": "Statut",
        "paid": "Payée le {date}",
        "refunded": "Remboursée le {date}",
        "pending": "En attente de paiement",
        "head_office": "Siège social",
        "office": "Bureau",
        "phone": "Tél.",
        "email": "E-mail",
        "website": "Site web",
        "customer": "Client",
        "customer_name": "Nom client",
        "contact": "Contact",
        "address": "Adresse",
        "order": "N° ordre",
        "description": "Description",
        "quantity": "Qté",
        "unit_price": "PU",
        "total_price": "PT",
        "subtotal": "Sous-total",
        "vat": "T.V.A.",
        "total": "Total",
        "method": "Moyen de paiement",
        "reference": "Référence du paiement",
        "pending_note": "Indiquez la référence {reference} dans le motif de votre paiement.",
        "refund_note": "Ce paiement a été remboursé le {date}.",
        "reason": "Motif : {note}",
        "bank": "Informations bancaires",
        "bank_name": "Nom de la banque",
        "bank_account_name": "Intitulé",
        "bank_account_number": "Numéro de compte",
        "bank_swift": "Code Swift",
        "signature": "Nom et signature :",
        "plan": "Formule {plan}, facturation {cycle}",
        "addon": "Option {addon}, facturation {cycle}",
        "credits": " : {count} crédits Trasséo",
        "subscription": "abonnement à la plateforme Trasséo",
    },
    "en": {
        "pro_forma": "PRO FORMA",
        "number": "No.",
        "date": "Date",
        "status": "Status",
        "paid": "Paid on {date}",
        "refunded": "Refunded on {date}",
        "pending": "Awaiting payment",
        "head_office": "Head office",
        "office": "Office",
        "phone": "Phone",
        "email": "Email",
        "website": "Website",
        "customer": "Customer",
        "customer_name": "Customer name",
        "contact": "Contact",
        "address": "Address",
        "order": "No.",
        "description": "Description",
        "quantity": "Qty",
        "unit_price": "Unit price",
        "total_price": "Total",
        "subtotal": "Subtotal",
        "vat": "VAT",
        "total": "Total",
        "method": "Payment method",
        "reference": "Payment reference",
        "pending_note": "Please quote reference {reference} with your payment.",
        "refund_note": "This payment was refunded on {date}.",
        "reason": "Reason: {note}",
        "bank": "Bank details",
        "bank_name": "Bank",
        "bank_account_name": "Account name",
        "bank_account_number": "Account number",
        "bank_swift": "Swift code",
        "signature": "Name and signature:",
        "plan": "{plan} plan, {cycle} billing",
        "addon": "{addon} add-on, {cycle} billing",
        "credits": ": {count} Trasséo credits",
        "subscription": "Trasséo platform subscription",
    },
}
EN_NAMES = {
    "Équipe": "Team",
    "mensuelle": "monthly",
    "annuelle": "annual",
    "à l'usage": "pay-as-you-go",
    "Rédaction de projets": "Project drafting",
    "Paiement en ligne": "Online payment",
    "Virement bancaire": "Bank transfer",
    "Espèces": "Cash",
    "Autre": "Other",
}
TITLES_EN = {"FACTURE": "INVOICE"}


def _money(amount: Decimal, currency: str, language: str) -> str:
    whole, _, cents = f"{amount:,.2f}".partition(".")
    if language == "en":
        return f"{whole}.{cents} {currency}"
    return f"{whole.replace(',', ' ')},{cents} {currency}"


def split_vat(total: Decimal, rate: Decimal) -> tuple[Decimal, Decimal]:
    """Prix toutes taxes comprises : (hors taxes, T.V.A.) arrondis au centime."""
    cent = Decimal("0.01")
    subtotal = (total * 100 / (100 + rate)).quantize(cent, ROUND_HALF_UP)
    return subtotal, total - subtotal


def _e(value: object) -> str:
    return html.escape(str(value or ""))


def _line(label: str, value: str | None) -> str:
    return f"<p><b>{_e(label)}</b> {_e(value)}</p>" if value else ""


@dataclass
class Content:
    """Textes de la facture, déjà traduits et mis en forme (HTML simple par bloc)."""

    title: str
    company: str
    legal: str
    contact: str
    customer_label: str
    customer: str
    reference: str
    columns: tuple[str, str, str, str, str]
    item: str
    unit: str
    totals: list[tuple[str, str]]
    notes: str
    bank_label: str
    bank: str
    signatory_title: str
    signature: str
    thanks: str
    footnote: str


def content(
    payment: Payment, issuer: InvoiceIssuer, customer: InvoiceCustomer, language: str
) -> Content:
    lang = language if language in LABELS else "fr"
    label = LABELS[lang]
    colon = " :" if lang == "fr" else ":"

    def name(value: str) -> str:
        return EN_NAMES.get(value, value) if lang == "en" else value

    def lines(pairs: list[tuple[str, str | None]]) -> str:
        return "".join(_line(f"{text}{colon}", value) for text, value in pairs)

    cycle = name(CYCLE_NAMES.get(payment.cycle, payment.cycle))
    if payment.addon:
        item = label["addon"].format(
            addon=name(ADDON_NAMES.get(payment.addon, payment.addon)), cycle=cycle
        )
    else:
        item = label["plan"].format(
            plan=name(PLAN_NAMES.get(payment.plan, payment.plan)), cycle=cycle
        )
    if payment.credits:
        item += label["credits"].format(count=payment.credits)
    item = f"{item} ({label['subscription']})"

    title = issuer.document_title or "FACTURE"
    if lang == "en":
        title = TITLES_EN.get(title.upper(), title)
    pending = payment.status == PaymentStatus.PENDING
    refunded = payment.status == PaymentStatus.REFUNDED and payment.refunded_at is not None
    if pending:
        title = f"{title} {label['pro_forma']}"
        number = payment.reference
        state = label["pending"]
    elif refunded:
        number = payment.receipt_number or payment.reference
        state = label["refunded"].format(date=f"{payment.refunded_at:%d/%m/%Y}")
    else:
        number = payment.receipt_number or payment.reference
        state = label["paid"].format(date=f"{(payment.paid_at or payment.created_at):%d/%m/%Y}")
    issued = payment.paid_at if (payment.paid_at and not pending) else payment.created_at

    rate = issuer.vat_rate or Decimal("0")
    subtotal, vat = split_vat(payment.amount, rate)
    rate_text = f"{rate.normalize():f}".replace(".", "," if lang == "fr" else ".")
    tax = "N. Impôt" if lang == "fr" else "Tax no."

    notes = lines(
        [
            (label["method"], name(METHOD_NAMES.get(payment.method, payment.method))),
            (label["reference"], payment.reference),
        ]
    )
    if pending:
        notes += f"<p>{_e(label['pending_note'].format(reference=number))}</p>"
    if refunded:
        text = label["refund_note"].format(date=f"{payment.refunded_at:%d/%m/%Y}")
        if payment.note:
            text += " " + label["reason"].format(note=payment.note)
        notes += f"<p>{_e(text)}</p>"

    return Content(
        title=title,
        company=issuer.company_name or "",
        legal=lines([("RCCM", issuer.rccm), ("Id. Nat.", issuer.id_nat), (tax, issuer.tax_number)]),
        contact=lines(
            [
                (label["head_office"], issuer.head_office),
                *((label["office"], office) for office in offices(issuer)),
                (label["phone"], issuer.phones),
                (label["email"], issuer.emails),
                (label["website"], issuer.website),
            ]
        ),
        customer_label=label["customer"],
        customer=lines(
            [
                (label["customer_name"], customer.name),
                (label["contact"], customer.contact),
                (label["address"], customer.address),
                (label["phone"], customer.phone),
                (label["email"], customer.email),
                ("RCCM", customer.rccm),
                ("Id. Nat.", customer.id_nat),
                (tax, customer.tax_number),
            ]
        ),
        reference=lines(
            [
                (label["number"], number),
                (label["date"], f"{issued:%d/%m/%Y}"),
                (label["status"], state),
            ]
        ),
        columns=(
            label["order"],
            label["description"],
            label["quantity"],
            label["unit_price"],
            label["total_price"],
        ),
        item=item,
        unit=_money(subtotal, payment.currency, lang),
        totals=[
            (label["subtotal"], _money(subtotal, payment.currency, lang)),
            (f"{label['vat']} ({rate_text} %)", _money(vat, payment.currency, lang)),
            (label["total"], _money(payment.amount, payment.currency, lang)),
        ],
        notes=notes,
        bank_label=label["bank"],
        bank=lines(
            [
                (label[key], getattr(issuer, key))
                for key in ("bank_name", "bank_account_name", "bank_account_number", "bank_swift")
            ]
        ),
        signatory_title=issuer.signatory_title or "",
        signature=f"{label['signature']} {issuer.signatory_name or ''}".strip(),
        thanks=issuer.thanks_note or "",
        footnote=issuer.footer_note or "",
    )


_CSS = (
    "* { font-family: sans-serif; font-size: 9pt; line-height: 1.3; color: #17242a; }"
    " p { margin: 0 0 1.5pt 0; }"
)
LEFT, RIGHT, TOP, BOTTOM = 42.0, 553.0, 42.0, 800.0
BORDER = (0.72, 0.77, 0.76)


def _rgb(color: str) -> tuple[float, float, float]:
    value = color.lstrip("#")
    return tuple(int(value[i : i + 2], 16) / 255 for i in (0, 2, 4))  # type: ignore[return-value]


class _Pages:
    """Pose les blocs de haut en bas et passe à la page suivante quand la place manque."""

    def __init__(self) -> None:
        import pymupdf

        self.pdf = pymupdf.open()
        self.page = self.pdf.new_page(width=595, height=842)
        self.y = TOP

    def need(self, height: float) -> None:
        if self.y + height > BOTTOM:
            self.page = self.pdf.new_page(width=595, height=842)
            self.y = TOP

    def html(self, x0: float, x1: float, y: float, body: str, css: str = "") -> float:
        """Écrit le bloc à partir de y ; rend la hauteur utilisée."""
        import pymupdf

        if not body:
            return 0.0
        room = 600.0
        spare, _ = self.page.insert_htmlbox(pymupdf.Rect(x0, y, x1, y + room), body, css=_CSS + css)
        return room - spare if spare >= 0 else room

    def measure(self, x0: float, x1: float, body: str, css: str = "") -> float:
        """Hauteur du bloc, mesurée sur une page de brouillon."""
        import pymupdf

        if not body:
            return 0.0
        scratch = pymupdf.open()
        page = scratch.new_page(width=595, height=842)
        room = 600.0
        spare, _ = page.insert_htmlbox(pymupdf.Rect(x0, 0, x1, room), body, css=_CSS + css)
        return room - spare if spare >= 0 else room


def render(content: Content, logo: bytes, color: str) -> bytes:
    import pymupdf

    accent = _rgb(color)
    out = _Pages()
    page = out.page

    # En-tête : logo à gauche, titre et raison sociale à droite.
    image = pymupdf.Pixmap(logo)
    width = 140.0
    height = min(width * image.height / image.width, 80.0)
    width = height * image.width / image.height
    page.insert_image(pymupdf.Rect(LEFT, TOP, LEFT + width, TOP + height), stream=logo)
    title_h = out.html(
        300,
        RIGHT,
        TOP,
        f"<p class='t'>{_e(content.title)}</p><p class='c'>{_e(content.company)}</p>",
        f".t {{ font-size: 22pt; font-weight: bold; text-align: right; color: {color}; }}"
        " .c { font-size: 10pt; font-weight: bold; text-align: right; }",
    )
    out.y = TOP + max(height, title_h) + 8
    page.draw_line((LEFT, out.y), (RIGHT, out.y), color=accent, width=1.5)
    out.y += 6

    # Éditeur : identifiants légaux à gauche, coordonnées à droite.
    used = max(
        out.html(LEFT, 205, out.y, content.legal), out.html(215, RIGHT, out.y, content.contact)
    )
    out.y += used + 4
    page.draw_line((LEFT, out.y), (RIGHT, out.y), color=BORDER, width=0.5)
    out.y += 10

    # Client et références de la facture, dans deux cadres.
    label_css = f".l {{ font-weight: bold; color: {color}; font-size: 8pt; }}"
    customer = f"<p class='l'>{_e(content.customer_label.upper())}</p>{content.customer}"
    pad = 6
    left_h = out.measure(LEFT + pad, 360 - pad, customer, label_css)
    right_h = out.measure(370 + pad, RIGHT - pad, content.reference)
    box_h = max(left_h, right_h) + 2 * pad
    out.html(LEFT + pad, 360 - pad, out.y + pad, customer, label_css)
    out.html(370 + pad, RIGHT - pad, out.y + pad, content.reference)
    page.draw_rect(pymupdf.Rect(LEFT, out.y, 360, out.y + box_h), color=BORDER, width=0.5)
    page.draw_rect(pymupdf.Rect(370, out.y, RIGHT, out.y + box_h), color=BORDER, width=0.5)
    out.y += box_h + 14

    # Lignes de la facture.
    cols = [LEFT, 92, 352, 392, 472, RIGHT]
    aligns = ["center", "left", "center", "right", "right"]

    def row(cells: list[str], *, header: bool = False, first: int = 0, fill: Any = None) -> None:
        css = "p, * { text-align: %s; }" + (
            " * { color: #ffffff; font-weight: bold; }" if header else ""
        )
        heights = [
            out.measure(cols[i] + 4, cols[i + 1] - 4, f"<p>{cell}</p>", css % aligns[i])
            for i, cell in enumerate(cells, start=first)
        ]
        h = max(heights) + 8
        out.need(h)
        for i, cell in enumerate(cells, start=first):
            rect = pymupdf.Rect(cols[i], out.y, cols[i + 1], out.y + h)
            out.page.draw_rect(rect, color=accent if header else BORDER, fill=fill, width=0.5)
            out.html(cols[i] + 4, cols[i + 1] - 4, out.y + 4, f"<p>{cell}</p>", css % aligns[i])
        out.y += h

    row([_e(c) for c in content.columns], header=True, fill=accent)
    row(["01", _e(content.item), "1", _e(content.unit), _e(content.unit)])
    for index, (text, amount) in enumerate(content.totals):
        last = index == len(content.totals) - 1
        row(
            [f"<b>{_e(text)}</b>", f"<b>{_e(amount)}</b>" if last else _e(amount)],
            first=3,
            fill=(0.93, 0.95, 0.95) if last else None,
        )
    out.y += 10

    if content.notes:
        out.need(out.measure(LEFT, RIGHT, content.notes) + 10)
        out.y += out.html(LEFT, RIGHT, out.y, content.notes) + 12

    # Coordonnées bancaires et signature.
    bank = f"<p class='l'>{_e(content.bank_label.upper())}</p>{content.bank}"
    sign = (
        f"<p style='text-align:center'><b>{_e(content.signatory_title)}</b></p>"
        f"<p style='text-align:center'>{_e(content.signature)}</p>"
    )
    bank_h = out.measure(LEFT + pad, 330 - pad, bank, label_css) + 2 * pad
    out.need(max(bank_h, 70) + 40)
    out.html(LEFT + pad, 330 - pad, out.y + pad, bank, label_css)
    out.page.draw_rect(pymupdf.Rect(LEFT, out.y, 330, out.y + bank_h), color=BORDER, width=0.5)
    out.html(350, RIGHT, out.y, sign)
    out.y += max(bank_h, 70) + 16

    if content.thanks:
        out.y += (
            out.html(
                LEFT,
                RIGHT,
                out.y,
                f"<p>{_e(content.thanks)}</p>",
                "p { text-align: center; font-style: italic; }",
            )
            + 4
        )
    if content.footnote:
        out.html(
            LEFT,
            RIGHT,
            out.y,
            f"<p>{_e(content.footnote)}</p>",
            "* { text-align: center; font-size: 7.5pt; color: #5b6b70; }",
        )
    out.pdf.set_metadata({"title": content.title, "producer": "Trasséo"})
    return bytes(out.pdf.tobytes(garbage=3, deflate=True))


# --- Assemblage --------------------------------------------------------------------------


async def resolve(
    session: AsyncSession, organization: Organization
) -> tuple[InvoiceIssuer, InvoiceCustomer, bytes]:
    """Éditeur, client et logo appliqués aux factures de ce client."""
    platform = await settings_row(session, None)
    own = await settings_row(session, organization.id)
    issuer = merge(DEFAULT_ISSUER, stored_issuer(platform), stored_issuer(own))
    customer = stored_customer(own)
    if not customer.name:
        customer.name = organization.name
    logo = (own.logo if own and own.logo else None) or (
        platform.logo if platform and platform.logo else None
    )
    return issuer, customer, logo or default_logo()


async def pdf(session: AsyncSession, payment: Payment, organization: Organization) -> bytes:
    printable = payment.receipt_number is not None or payment.status == PaymentStatus.PENDING
    if not printable:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Aucune facture : paiement non encaissé")
    issuer, customer, logo = await resolve(session, organization)
    if not customer.email and payment.paid_by:
        payer = await session.get(User, payment.paid_by)
        customer.email = payer.email if payer else None
    text = content(payment, issuer, customer, organization.default_language or "fr")
    return await asyncio.to_thread(render, text, logo, issuer.color or "#0F5F58")


def filename(payment: Payment) -> str:
    if payment.receipt_number:
        return f"facture-{payment.receipt_number}.pdf"
    return f"facture-pro-forma-{payment.reference}.pdf"


def headers(payment: Payment) -> dict[str, str]:
    return {"Content-Disposition": f'attachment; filename="{filename(payment)}"'}
