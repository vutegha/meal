"""Reçu PDF d'un paiement encaissé ou remboursé, pour l'espace et l'administration."""

import asyncio
from decimal import Decimal

from fastapi import HTTPException, status

from app.core.config import get_settings
from app.documents.render import Layout, RenderedDocument, Section, to_pdf
from app.i18n import resolve, tr
from app.models import Organization, Payment, PaymentStatus

PLAN_NAMES = {"solo": "Solo", "pro": "Pro", "team": "Équipe", "institution": "Organisation"}
ADDON_NAMES = {"project_drafting": "Rédaction de projets"}
CYCLE_NAMES = {"monthly": "mensuelle", "annual": "annuelle", "usage": "à l'usage"}
METHOD_NAMES = {
    "online": "Paiement en ligne",
    "mobile_money": "Mobile money",
    "bank_transfer": "Virement bancaire",
    "cash": "Espèces",
    "other": "Autre",
}


def _money(amount: Decimal, currency: str, language: str = "fr") -> str:
    whole, _, cents = f"{amount:,.2f}".partition(".")
    if language == "en":
        return f"{whole}.{cents} {currency}"
    return f"{whole.replace(',', ' ')},{cents} {currency}"


def document(
    payment: Payment, organization: Organization, language: str | None = None
) -> RenderedDocument:
    """Reçu dans la langue demandée, par défaut celle de la personne qui le télécharge."""
    lang = resolve(language)
    app_name = get_settings().app_name
    paid_at = payment.paid_at or payment.created_at
    cycle = tr(CYCLE_NAMES.get(payment.cycle, payment.cycle), lang)
    item = tr(
        "Formule {plan}, facturation {cycle}",
        lang,
        plan=tr(PLAN_NAMES.get(payment.plan, payment.plan), lang),
        cycle=cycle,
    )
    if payment.addon:
        item = tr(
            "Option {addon}, facturation {cycle}",
            lang,
            addon=tr(ADDON_NAMES.get(payment.addon, payment.addon), lang),
            cycle=cycle,
        )
    if payment.credits:
        item += tr(" : {count} crédits Trasséo", lang, count=payment.credits)
    amount = _money(payment.amount, payment.currency, lang)
    content = (
        tr("| Désignation | Montant |", lang) + "\n|---|---|\n"
        f"| {item} | {amount} |\n"
        f"| **{tr('Total payé', lang)}** | **{amount}** |"
    )
    sections = [Section(tr("Détail", lang), content)]
    if payment.status == PaymentStatus.REFUNDED and payment.refunded_at:
        sections.append(
            Section(
                tr("Remboursement", lang),
                tr(
                    "Ce paiement a été remboursé le {date}.",
                    lang,
                    date=f"{payment.refunded_at:%d/%m/%Y}",
                )
                + (tr(" Motif : {note}", lang, note=payment.note) if payment.note else ""),
            )
        )
    return RenderedDocument(
        title=tr("Reçu {number}", lang, number=payment.receipt_number),
        subtitle=tr("{app}, abonnement à la plateforme", lang, app=app_name),
        meta=[
            (tr("Espace", lang), organization.name),
            (tr("Date de paiement", lang), f"{paid_at:%d/%m/%Y}"),
            (
                tr("Moyen de paiement", lang),
                tr(METHOD_NAMES.get(payment.method, payment.method), lang),
            ),
            (tr("Référence du paiement", lang), payment.reference),
        ],
        sections=sections,
        layout=Layout(
            footer=tr("{app} · reçu {number}", lang, app=app_name, number=payment.receipt_number)
        ),
    )


async def pdf(payment: Payment, organization: Organization) -> bytes:
    if payment.receipt_number is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Aucun reçu : paiement non encaissé")
    return await asyncio.to_thread(to_pdf, document(payment, organization))


def headers(payment: Payment) -> dict[str, str]:
    return {"Content-Disposition": f'attachment; filename="recu-{payment.receipt_number}.pdf"'}
