import contextlib
from uuid import UUID

import httpx
from fastapi import APIRouter, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import OrgAdmin, SessionDep
from app.core.db import system_session
from app.models import Organization, Payment, PaymentStatus, Subscription
from app.schemas.billing import (
    AddonCheckoutIn,
    AddonOut,
    AddonPrices,
    BillingUsage,
    Catalog,
    CheckoutIn,
    CheckoutOut,
    PaymentOut,
    PlanLimits,
    PlanOut,
    PlanPrices,
    SubscriptionAddonOut,
    SubscriptionOut,
)
from app.services import audit, invoicing, mobile_money
from app.services import billing as svc

router = APIRouter(tags=["abonnements"])


def _limits(plan: svc.Plan) -> PlanLimits:
    return PlanLimits(
        projects=svc.max_projects(plan.id),
        members=svc.max_members(plan.id),
        monthly_credits=svc.quota_plan(plan.id).monthly_credits,
    )


@router.get("/billing/plans", response_model=Catalog)
async def catalog(session: SessionDep) -> Catalog:
    """Formules et tarifs, publics : la page Tarifs du site les affiche sans connexion.

    Pendant le lancement gratuit, aucun prix ni moyen de paiement n'est publié, et chaque
    formule annonce les fonctions réellement ouvertes."""
    await svc.load_addon_prices(session)
    free = await svc.load_launch_mode(session)
    return Catalog(
        currency=svc.CURRENCY,
        trial_days=svc.TRIAL_DAYS,
        welcome_credits=svc.WELCOME_CREDITS,
        credit_packs=list(svc.CREDIT_PACKS),
        payment_instructions="" if free else svc.payment_instructions(),
        mobile_money_online=not free and mobile_money.enabled(),
        free_launch=free,
        plans=[
            PlanOut(
                id=plan.id,
                account_type=plan.account_type,
                prices=None
                if free
                else PlanPrices(monthly=plan.monthly, annual=plan.annual, credit=plan.credit),
                limits=_limits(plan),
                features=list(svc.free_features(plan.account_type) if free else plan.features),
            )
            for plan in svc.PLANS.values()
        ],
        addons=[
            AddonOut(
                id=addon.id,
                prices=AddonPrices(monthly=None, annual=None)
                if free
                else AddonPrices(monthly=addon.monthly, annual=addon.annual),
                monthly_credits=addon.monthly_credits,
                features=list(addon.features),
                available=free or addon.available,
            )
            for addon in svc.addons().values()
        ],
    )


async def _addons_out(session: SessionDep, sub: Subscription) -> list[SubscriptionAddonOut]:
    out = []
    for addon in svc.addons().values():
        addon_status = svc.addon_status(sub, addon.id)
        end = svc.addon_period_end(sub, addon.id)
        if addon_status is None or end is None:
            continue
        state = sub.addons[addon.id]
        out.append(
            SubscriptionAddonOut(
                id=addon.id,
                cycle=state["cycle"],
                status=addon_status,
                current_period_end=end,
                cancel_at_period_end=bool(state.get("cancel_at_period_end")),
                monthly_credits=addon.monthly_credits,
                credits_used_this_month=await svc.addon_credits_used_this_month(
                    session, sub.organization_id, addon
                ),
            )
        )
    return out


async def _out(session: SessionDep, sub: Subscription) -> SubscriptionOut:
    plan = svc.PLANS[sub.plan]
    org_id = sub.organization_id
    return SubscriptionOut(
        plan=sub.plan,
        account_type=plan.account_type,
        cycle=sub.cycle,
        status=svc.effective_status(sub),
        trial_ends_at=sub.trial_ends_at,
        current_period_end=sub.current_period_end,
        credits=sub.credits,
        cancel_at_period_end=sub.cancel_at_period_end,
        limits=_limits(plan),
        features=svc.features_of(sub),
        usage=BillingUsage(
            projects=await svc.count_projects(session, org_id),
            members=await svc.count_members(session, org_id),
            credits_used_this_month=await svc.credits_used_this_month(session, org_id),
        ),
        addons=await _addons_out(session, sub),
        free_launch=svc.free_launch(),
    )


@router.get("/orgs/{org_id}/billing", response_model=SubscriptionOut)
async def get_billing(org_id: UUID, _: OrgAdmin, session: SessionDep) -> SubscriptionOut:
    sub = await svc.get_subscription(session, org_id)
    out = await _out(session, sub)
    await session.commit()
    return out


# --- Mobile money en ligne (FlexPay ou pawaPay, C9) ---------------------------------------


def _mobile_phone(body: CheckoutIn | AddonCheckoutIn) -> str | None:
    """Numéro normalisé si le paiement part en ligne vers le téléphone, sinon None."""
    if body.method != "mobile_money" or not body.operator or not mobile_money.enabled():
        return None
    phone = mobile_money.normalize_phone(body.phone or "")
    if phone is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Numéro de téléphone invalide : indiquez-le avec l'indicatif du pays "
            "(ex. +243990000000)",
        )
    return phone


async def _start_mobile_money(
    payment: Payment, body: CheckoutIn | AddonCheckoutIn, phone: str | None
) -> None:
    if phone is None or body.operator is None:
        return
    try:
        name, external_id = await mobile_money.initiate(
            amount=payment.amount,
            currency=payment.currency,
            phone=phone,
            operator=body.operator,
            reference=payment.reference,
        )
    except (mobile_money.MobileMoneyError, httpx.HTTPError, ValueError) as exc:
        message = (
            str(exc)
            if isinstance(exc, mobile_money.MobileMoneyError)
            else "Le service de paiement ne répond pas : réessayez plus tard"
        )
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, message) from exc
    payment.provider = name
    payment.reference = external_id
    payment.note = f"{body.operator} {phone[:5]}…{phone[-2:]}"


async def refresh_mobile_money(session: AsyncSession, payment: Payment) -> None:
    """Redemande au prestataire l'état du paiement ; encaisse ou marque l'échec."""
    if payment.provider not in mobile_money.PROVIDERS or payment.status != PaymentStatus.PENDING:
        return
    state = await mobile_money.status(payment.provider, payment.reference)
    if state == "COMPLETED":
        sub = await svc.get_subscription(session, payment.organization_id, for_update=True)
        await svc.mark_paid(session, sub, payment)
        audit.record(
            session,
            organization_id=payment.organization_id,
            actor_id=payment.paid_by,
            action="addon.paid" if payment.addon else "subscription.paid",
            entity_type="payment",
            entity_id=payment.id,
            data={
                "amount": str(payment.amount),
                "method": "mobile_money",
                "provider": payment.provider,
            },
        )
    elif state == "FAILED":
        payment.status = PaymentStatus.FAILED


@router.post("/orgs/{org_id}/billing/payments/{payment_id}/refresh", response_model=CheckoutOut)
async def refresh_payment(
    org_id: UUID, payment_id: UUID, _: OrgAdmin, session: SessionDep
) -> CheckoutOut:
    """État d'un paiement mobile money en ligne (après confirmation sur le téléphone)."""
    payment = await _payment(session, org_id, payment_id, for_update=True)
    with contextlib.suppress(httpx.HTTPError):
        await refresh_mobile_money(session, payment)
    sub = await svc.get_subscription(session, org_id)
    out = CheckoutOut(
        payment=PaymentOut.model_validate(payment), subscription=await _out(session, sub)
    )
    await session.commit()
    return out


async def _provider_callback(name: str, external_id: str) -> dict[str, str]:
    async with system_session() as system:
        payment = await system.scalar(
            select(Payment)
            .where(Payment.provider == name, Payment.reference == external_id)
            .with_for_update()
        )
        if payment is not None:
            try:
                await refresh_mobile_money(system, payment)
            except httpx.HTTPError:
                return {"status": "retry"}
            await system.commit()
    return {"status": "ok"}


@router.post("/billing/pawapay/callback", status_code=status.HTTP_200_OK)
async def pawapay_callback(request: Request) -> dict[str, str]:
    """Notification de pawaPay : seul l'identifiant du dépôt est lu, l'état est redemandé."""
    try:
        body = await request.json()
        deposit_id = str(UUID(str(body.get("depositId"))))
    except (ValueError, AttributeError, TypeError):
        return {"status": "ignored"}
    return await _provider_callback(mobile_money.PAWAPAY, deposit_id)


@router.post("/billing/flexpay/callback", status_code=status.HTTP_200_OK)
async def flexpay_callback(request: Request) -> dict[str, str]:
    """Notification de FlexPay : seul le numéro de commande est lu, l'état est redemandé."""
    try:
        body = await request.json()
        order = str(body.get("orderNumber") or "").strip()
    except (ValueError, AttributeError, TypeError):
        return {"status": "ignored"}
    if not order or len(order) > 80:
        return {"status": "ignored"}
    return await _provider_callback(mobile_money.FLEXPAY, order)


@router.post("/orgs/{org_id}/billing/checkout", response_model=CheckoutOut)
async def checkout(
    org_id: UUID, body: CheckoutIn, admin: OrgAdmin, session: SessionDep
) -> CheckoutOut:
    phone = _mobile_phone(body)
    sub = await svc.get_subscription(session, org_id, for_update=True)
    payment = await svc.checkout(
        session,
        sub,
        plan_id=body.plan,
        cycle=body.cycle,
        pack=body.pack,
        user_id=admin.user_id,
        method=body.method,
    )
    await _start_mobile_money(payment, body, phone)
    audit.record(
        session,
        organization_id=org_id,
        actor_id=admin.user_id,
        action="subscription.paid" if payment.status == PaymentStatus.PAID else "payment.announced",
        entity_type="payment",
        entity_id=payment.id,
        data={
            "plan": payment.plan,
            "cycle": payment.cycle,
            "amount": str(payment.amount),
            "method": payment.method,
            "reference": payment.reference,
        },
    )
    out = CheckoutOut(
        payment=PaymentOut.model_validate(payment), subscription=await _out(session, sub)
    )
    await session.commit()
    return out


@router.post("/orgs/{org_id}/billing/cancel", response_model=SubscriptionOut)
async def cancel(org_id: UUID, admin: OrgAdmin, session: SessionDep) -> SubscriptionOut:
    """Arrête le renouvellement : l'espace garde sa formule jusqu'à la fin de la période."""
    sub = await svc.get_subscription(session, org_id)
    if sub.cycle == "usage" or svc.effective_status(sub) == "expired":
        raise HTTPException(status.HTTP_409_CONFLICT, "Aucun abonnement en cours à résilier")
    sub.cancel_at_period_end = True
    audit.record(
        session,
        organization_id=org_id,
        actor_id=admin.user_id,
        action="subscription.canceled",
        entity_type="subscription",
        entity_id=sub.id,
        data={"plan": sub.plan, "cycle": sub.cycle},
    )
    out = await _out(session, sub)
    await session.commit()
    return out


@router.post("/orgs/{org_id}/billing/addons/{addon_id}/checkout", response_model=CheckoutOut)
async def checkout_addon(
    org_id: UUID, addon_id: str, body: AddonCheckoutIn, admin: OrgAdmin, session: SessionDep
) -> CheckoutOut:
    phone = _mobile_phone(body)
    sub = await svc.get_subscription(session, org_id, for_update=True)
    payment = await svc.checkout_addon(
        session,
        sub,
        addon_id=addon_id,
        cycle=body.cycle,
        user_id=admin.user_id,
        method=body.method,
    )
    await _start_mobile_money(payment, body, phone)
    audit.record(
        session,
        organization_id=org_id,
        actor_id=admin.user_id,
        action="addon.paid" if payment.status == PaymentStatus.PAID else "payment.announced",
        entity_type="payment",
        entity_id=payment.id,
        data={
            "addon": payment.addon,
            "cycle": payment.cycle,
            "amount": str(payment.amount),
            "method": payment.method,
            "reference": payment.reference,
        },
    )
    out = CheckoutOut(
        payment=PaymentOut.model_validate(payment), subscription=await _out(session, sub)
    )
    await session.commit()
    return out


@router.post("/orgs/{org_id}/billing/addons/{addon_id}/cancel", response_model=SubscriptionOut)
async def cancel_addon(
    org_id: UUID, addon_id: str, admin: OrgAdmin, session: SessionDep
) -> SubscriptionOut:
    sub = await svc.get_subscription(session, org_id, for_update=True)
    svc.cancel_addon(sub, addon_id)
    audit.record(
        session,
        organization_id=org_id,
        actor_id=admin.user_id,
        action="addon.canceled",
        entity_type="subscription",
        entity_id=sub.id,
        data={"addon": addon_id},
    )
    out = await _out(session, sub)
    await session.commit()
    return out


@router.get("/orgs/{org_id}/billing/payments", response_model=list[PaymentOut])
async def list_payments(org_id: UUID, _: OrgAdmin, session: SessionDep) -> list[PaymentOut]:
    rows = await session.scalars(
        select(Payment)
        .where(Payment.organization_id == org_id)
        .order_by(Payment.created_at.desc(), Payment.id)
    )
    # La note de l'équipe de la plateforme (motif, référence interne) reste au back-office.
    return [PaymentOut.model_validate(row).model_copy(update={"note": ""}) for row in rows]


async def _payment(
    session: SessionDep, org_id: UUID, payment_id: UUID, *, for_update: bool = False
) -> Payment:
    payment = await session.get(Payment, payment_id, with_for_update=for_update)
    if payment is None or payment.organization_id != org_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Paiement introuvable")
    return payment


@router.post("/orgs/{org_id}/billing/payments/{payment_id}/cancel", response_model=PaymentOut)
async def cancel_payment(
    org_id: UUID, payment_id: UUID, admin: OrgAdmin, session: SessionDep
) -> Payment:
    """Annule un virement ou un envoi mobile money annoncé et pas encore reçu."""
    payment = await _payment(session, org_id, payment_id, for_update=True)
    if payment.status != PaymentStatus.PENDING:
        raise HTTPException(status.HTTP_409_CONFLICT, "Ce paiement n'est plus en attente")
    payment.status = PaymentStatus.CANCELED
    audit.record(
        session,
        organization_id=org_id,
        actor_id=admin.user_id,
        action="payment.canceled",
        entity_type="payment",
        entity_id=payment.id,
        data={"reference": payment.reference},
    )
    await session.commit()
    await session.refresh(payment)
    return payment


@router.get("/orgs/{org_id}/billing/payments/{payment_id}/receipt.pdf")
async def payment_receipt(
    org_id: UUID, payment_id: UUID, _: OrgAdmin, session: SessionDep
) -> Response:
    payment = await _payment(session, org_id, payment_id)
    organization = await session.get(Organization, org_id)
    assert organization is not None
    content = await invoicing.pdf(session, payment, organization)
    return Response(content, media_type="application/pdf", headers=invoicing.headers(payment))
