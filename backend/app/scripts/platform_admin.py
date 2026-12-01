"""Accorde (ou retire avec --revoke) l'accès à l'administration de la plateforme.

uv run python -m app.scripts.platform_admin personne@exemple.org
uv run python -m app.scripts.platform_admin personne@exemple.org --revoke

Avec --create, crée d'abord un compte dédié, sans organisation, s'il n'existe pas.
Le mot de passe initial est demandé (ou lu sur l'entrée standard) et n'apparaît donc ni dans
la commande ni dans l'historique ; il devra être changé à la première connexion :

uv run python -m app.scripts.platform_admin admin@exemple.org --create --name "Administrateur"
"""

import argparse
import asyncio
import getpass
import sys

from sqlalchemy import func, select

from app.core.db import system_session
from app.core.security import hash_password
from app.models import User

MIN_PASSWORD = 8


async def create(email: str, full_name: str, password: str) -> int:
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
                # Mot de passe connu de l'exploitant : la personne en choisit un à la connexion.
                must_change_password=True,
            )
        )
        await session.commit()
    print(f"Compte d'administration de la plateforme créé pour {email}.")
    return 0


async def main(email: str, revoke: bool) -> int:
    async with system_session() as session:
        user = await session.scalar(select(User).where(func.lower(User.email) == email.lower()))
        if user is None:
            print(f"Aucun compte pour {email} : la personne doit d'abord s'inscrire.")
            return 1
        user.is_platform_admin = not revoke
        await session.commit()
    state = "retiré à" if revoke else "accordé à"
    print(f"Accès à l'administration de la plateforme {state} {email}.")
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
    parser.add_argument("--name", default="Administration", help="nom affiché (avec --create)")
    args = parser.parse_args()
    if args.create and args.revoke:
        parser.error("--create et --revoke sont incompatibles")
    if args.create:
        sys.exit(asyncio.run(create(args.email, args.name, _read_password())))
    sys.exit(asyncio.run(main(args.email, args.revoke)))
