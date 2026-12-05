"""Base de la démonstration publique : création, migrations, données LEDINX, remise à zéro.

    python -m app.scripts.demo_db setup     # crée la base si besoin, migre, ajoute les données
    python -m app.scripts.demo_db reset     # efface la base et les fichiers, puis recommence
    python -m app.scripts.demo_db schedule  # remise à zéro chaque jour à DEMO_RESET_HOUR (UTC)

Lancé par les services `demo-setup` et `demo-reset` de docker-compose (profil « demo »).
Par sécurité, refuse de toucher une base si DEMO_MODE n'est pas activé ou si le nom de la base
ne contient pas « demo » : la base commerciale ne peut pas être effacée par erreur.
"""

import asyncio
import logging
import shutil
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import get_settings

logger = logging.getLogger("demo_db")
BACKEND = Path(__file__).resolve().parents[2]


def _owner_url() -> str:
    settings = get_settings()
    return settings.migration_database_url or settings.database_url


def _check() -> str:
    settings = get_settings()
    database = make_url(_owner_url()).database or ""
    if not settings.demo_password:
        raise SystemExit("Définir DEMO_PASSWORD dans .env (mot de passe du compte de la démo).")
    if not settings.demo_mode or "demo" not in database:
        raise SystemExit(
            "Refusé : DEMO_MODE=true et une base dont le nom contient « demo » sont requis "
            f"(base actuelle : {database or 'inconnue'})."
        )
    return database


async def _admin(statements: list[str]) -> None:
    """Instructions sur le serveur (CREATE/DROP DATABASE), hors transaction."""
    url = make_url(_owner_url()).set(database="postgres")
    engine = create_async_engine(url, isolation_level="AUTOCOMMIT")
    async with engine.connect() as conn:
        for statement in statements:
            await conn.execute(text(statement))
    await engine.dispose()


async def _exists(database: str) -> bool:
    url = make_url(_owner_url()).set(database="postgres")
    engine = create_async_engine(url)
    async with engine.connect() as conn:
        found = await conn.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": database}
        )
    await engine.dispose()
    return bool(found)


def _wipe_files() -> None:
    settings = get_settings()
    if settings.storage_backend != "local":
        return
    root = Path(settings.storage_local_path)
    if not root.exists():
        return
    for child in root.iterdir():
        if child.is_dir():
            shutil.rmtree(child, ignore_errors=True)
        else:
            child.unlink(missing_ok=True)


async def _migrate_and_seed() -> None:
    await asyncio.to_thread(subprocess.run, ["alembic", "upgrade", "head"], cwd=BACKEND, check=True)
    from app.scripts import db_login

    await db_login.main()
    from app.core.db import engine, system_session
    from app.scripts.seed_demo import seed_demo

    async with system_session() as session:
        created = await seed_demo(session)
    await engine.dispose()
    print("Données de démonstration créées." if created else "Données déjà présentes.")


async def setup() -> None:
    database = _check()
    if not await _exists(database):
        await _admin([f'CREATE DATABASE "{database}"'])
        print(f"Base {database} créée.")
    await _migrate_and_seed()


async def reset() -> None:
    database = _check()
    await _admin(
        [f'DROP DATABASE IF EXISTS "{database}" WITH (FORCE)', f'CREATE DATABASE "{database}"']
    )
    _wipe_files()
    print(f"Base {database} remise à zéro.")
    await _migrate_and_seed()


def _next_run(now: datetime, hour: int) -> datetime:
    run = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    return run if run > now else run + timedelta(days=1)


async def schedule() -> None:
    _check()
    hour = get_settings().demo_reset_hour
    while True:
        now = datetime.now(UTC)
        run = _next_run(now, hour)
        print(f"Prochaine remise à zéro de la démonstration : {run:%Y-%m-%d %H:%M} UTC")
        await asyncio.sleep((run - now).total_seconds())
        try:
            # Chaque remise à zéro dans un processus neuf : aucune connexion gardée sur
            # l'ancienne base.
            await asyncio.to_thread(
                subprocess.run, [sys.executable, "-m", "app.scripts.demo_db", "reset"], check=True
            )
        except subprocess.CalledProcessError:
            logger.exception("Échec de la remise à zéro de la démonstration")


COMMANDS = {"setup": setup, "reset": reset, "schedule": schedule}


def main() -> None:
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command not in COMMANDS:
        raise SystemExit(f"Usage : python -m app.scripts.demo_db {{{'|'.join(COMMANDS)}}}")
    asyncio.run(COMMANDS[command]())


if __name__ == "__main__":
    main()
