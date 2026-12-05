"""Accorde (ou retire avec --revoke) l'accès à l'administration de la plateforme.

uv run python -m app.scripts.platform_admin personne@exemple.org
uv run python -m app.scripts.platform_admin personne@exemple.org --revoke

Un membre d'une organisation ne peut pas recevoir cet accès : l'équipe de la plateforme a un
compte dédié, sans organisation.

Téléphone perdu et codes de secours épuisés : --reset-mfa retire la double authentification du
compte et ferme ses sessions ; la personne la réactive à sa prochaine connexion.

uv run python -m app.scripts.platform_admin admin@exemple.org --reset-mfa

Avec --create, crée d'abord un compte dédié, sans organisation, s'il n'existe pas.
Le mot de passe initial est demandé (ou lu sur l'entrée standard) et n'apparaît donc ni dans
la commande ni dans l'historique ; il devra être changé à la première connexion :

uv run python -m app.scripts.platform_admin admin@exemple.org --create --name "Administrateur"

Avec --support, le compte reçoit le rôle Support : il consulte le back-office, aide les comptes
(liens de réinitialisation, fermeture des sessions) et traite les demandes, mais ne confirme ni
ne rembourse de paiement, ne change ni formule, ni prix, ni réglage, ne suspend aucun compte et
ne retire la double authentification de personne. Sans --support, le rôle est « admin » :

uv run python -m app.scripts.platform_admin support@exemple.org --create --support
"""

import argparse
import asyncio
import getpass
import sys

from sqlalchemy import delete, func, select

from app.core.db import system_session
from app.core.security import hash_password
from app.models import Membership, Passkey, PlatformAuditLog, User, UserSession
from app.services import mfa

MIN_PASSWORD = 8


async def create(email: str, full_name: str, password: str, role: str = "admin") -> int:
    """Crée un compte administrateur de la plateforme, à mot de passe provisoire."""
    if len(password) < MIN_PASSWORD:
        print(f"Mot de passe trop court ({MIN_PASSWORD} caractères au moins).")
        return 1
    async with system_session() as session:
        email = email.lower()
        if await session.scalar(select(User.id).where(func.lower(User.email) == email)):
            print(f"Un compte existe déjà pour {email} : relancez sans --create.")
            return 1
        session.add(
            User(
                email=email,
                full_name=full_name,
                password_hash=hash_password(password),
                is_platform_admin=True,
                platform_role=role,
                # Mot de passe connu de l'exploitant : la personne en choisit un à la connexion.
                must_change_password=True,
            )
        )
        await session.flush()
        session.add(
            PlatformAuditLog(
                actor_id=None,
                action="platform_admin.created",
                entity_type="user",
                data={"email": email, "role": role, "by": "script"},
            )
        )
        await session.commit()
    print(f"Compte d'administration de la plateforme ({role}) créé pour {email}.")
    return 0


async def main(email: str, revoke: bool, role: str = "admin") -> int:
    async with system_session() as session:
        user = await session.scalar(select(User).where(func.lower(User.email) == email.lower()))
        if user is None:
            print(f"Aucun compte pour {email} : la personne doit d'abord s'inscrire.")
            return 1
        if not revoke and await session.scalar(
            select(Membership.id).where(Membership.user_id == user.id).limit(1)
        ):
            print(
                f"{email} est membre d'une organisation : un administrateur de la plateforme ne "
                "peut pas l'être. Créez un compte dédié avec --create."
            )
            return 1
        user.is_platform_admin = not revoke
        if not revoke:
            user.platform_role = role
        if revoke:
            # Plus d'accès au back-office : les sessions ouvertes sont fermées.
            await session.execute(delete(UserSession).where(UserSession.user_id == user.id))
        session.add(
            PlatformAuditLog(
                actor_id=None,
                action="platform_admin.revoked" if revoke else "platform_admin.granted",
                entity_type="user",
                entity_id=user.id,
                data={"email": user.email, "role": role, "by": "script"},
            )
        )
        await session.commit()
    state = "retiré à" if revoke else f"({role}) accordé à"
    print(f"Accès à l'administration de la plateforme {state} {email}.")
    return 0


async def reset_mfa(email: str) -> int:
    async with system_session() as session:
        user = await session.scalar(select(User).where(func.lower(User.email) == email.lower()))
        if user is None:
            print(f"Aucun compte pour {email}.")
            return 1
        mfa.reset_all(user)
        await session.execute(delete(Passkey).where(Passkey.user_id == user.id))
        await session.execute(delete(UserSession).where(UserSession.user_id == user.id))
        session.add(
            PlatformAuditLog(
                actor_id=None,
                action="mfa.reset",
                entity_type="user",
                entity_id=user.id,
                data={"email": user.email, "by": "script"},
            )
        )
        await session.commit()
    print(f"Double authentification retirée pour {email} : à réactiver à la connexion.")
    return 0


def _read_password() -> str:
    if not sys.stdin.isatty():
        return sys.stdin.readline().rstrip("\r\n")
    password = getpass.getpass("Mot de passe initial : ")
    if getpass.getpass("Confirmez : ") != password:
        sys.exit("Les deux saisies diffèrent.")
    return password


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("email")
    parser.add_argument("--revoke", action="store_true")
    parser.add_argument("--create", action="store_true", help="crée le compte s'il n'existe pas")
    parser.add_argument(
        "--reset-mfa", action="store_true", help="retire la double authentification"
    )
    parser.add_argument(
        "--support", action="store_true", help="rôle Support : back-office sans gestes sensibles"
    )
    parser.add_argument("--name", default="Administration", help="nom affiché (avec --create)")
    args = parser.parse_args()
    if args.create and args.revoke:
        parser.error("--create et --revoke sont incompatibles")
    role = "support" if args.support else "admin"
    if args.reset_mfa:
        sys.exit(asyncio.run(reset_mfa(args.email)))
    if args.create:
        sys.exit(asyncio.run(create(args.email, args.name, _read_password(), role)))
    sys.exit(asyncio.run(main(args.email, args.revoke, role)))
