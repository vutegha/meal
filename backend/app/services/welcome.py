"""E-mail de bienvenue, signé « L'équipe Trasséo », envoyé une fois le compte ouvert : juste après
la confirmation de l'adresse, ou dès l'inscription quand la confirmation n'est pas demandée."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app import i18n
from app.core.config import get_settings
from app.i18n import tr
from app.models import Membership, Organization, User
from app.services import mailer
from app.services.billing import PLAN_NAMES, free_launch


def _trial_line(org: Organization, language: str) -> str:
    sub = org.subscription
    if free_launch() or sub is None or sub.status != "trialing" or sub.trial_ends_at is None:
        return ""
    fmt = "%d/%m/%Y" if language == "fr" else "%Y-%m-%d"
    line = tr(
        "Votre essai de la formule {plan} est ouvert jusqu'au {date}.",
        language,
        plan=tr(PLAN_NAMES.get(sub.plan, sub.plan), language),
        date=sub.trial_ends_at.strftime(fmt),
    )
    if sub.credits:
        line += " " + tr(
            "{credits} crédits de génération vous sont offerts.", language, credits=sub.credits
        )
    return line + "\n\n"


def compose(user: User, org: Organization | None) -> tuple[str, str]:
    """Objet et texte de l'e-mail, dans la langue de la personne."""
    settings = get_settings()
    language = i18n.resolve(user.language)
    space = org.name if org else settings.app_name
    link = settings.public_url.rstrip("/") + (f"/orgs/{org.id}" if org else "/")
    subject = tr("Bienvenue sur {app}", language, app=settings.app_name)
    body = tr(
        "Bonjour {name},\n\nBienvenue sur {app} ! Votre espace « {space} » est prêt.\n\n"
        "{trial}Pour bien démarrer :\n"
        "1. Créez votre premier projet et son cadre logique.\n"
        "2. Invitez votre équipe (Organisation > Équipe) et donnez à chacun son rôle.\n"
        "3. Planifiez les activités : {app} vous propose les dates et les responsables, puis "
        "rappelle à chacun ce qui l'attend.\n"
        "4. Activez la double authentification dans Mon compte.\n\n"
        "Votre espace : {link}\n\n"
        "Une question ? Écrivez-nous à {contact}.\n\nL'équipe {app}",
        language,
        name=user.full_name,
        app=settings.app_name,
        space=space,
        trial=_trial_line(org, language) if org else "",
        link=link,
        contact=settings.services_contact_email,
    )
    return subject, body


async def send(session: AsyncSession, user: User) -> bool:
    org = await session.scalar(
        select(Organization)
        .join(Membership, Membership.organization_id == Organization.id)
        .where(Membership.user_id == user.id)
        .order_by(Membership.created_at)
        .limit(1)
        .options(selectinload(Organization.subscription))
    )
    subject, body = compose(user, org)
    return await mailer.send(user.email, subject, body)
