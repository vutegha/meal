"""Change de SECRET_KEY sans perdre ce qui est chiffré avec elle.

Le contact des plaignants, les numéros des échanges SMS et WhatsApp, le téléphone des
utilisateurs, le mot de passe et le jeton OAuth SMTP des organisations, les secrets de double
authentification et l'empreinte qui permet de retrouver un numéro dépendent de SECRET_KEY.
Après avoir mis la nouvelle valeur dans `.env` et redémarré, lancer :

    docker compose exec api python -m app.scripts.rotate_secret_key

L'ancienne clé est demandée au clavier (ou lue dans la variable OLD_SECRET_KEY), pour ne pas
rester dans l'historique du terminal. Tout est rechiffré avec la nouvelle clé en une seule
transaction ; relancer le script ne change plus rien. Fermer ensuite les sessions ouvertes avec
`app.scripts.revoke_sessions` si l'ancienne clé a fuité.
"""

import asyncio
import getpass
import os
import sys
from typing import Any

from sqlalchemy import Text, column, select, table, update

from app.core import crypto
from app.core.config import get_settings
from app.core.db import system_session
from app.models import User

# Lecture brute : le type EncryptedText du modèle déchiffrerait avec la clé courante seulement.
feedback = table(
    "feedback_entries", column("id"), column("contact", Text), column("contact_index", Text)
)
# Numéros des échanges SMS et WhatsApp, et téléphone des utilisateurs (alertes).
messages = table("sms_messages", column("id"), column("phone", Text), column("phone_index", Text))
users = table("users", column("id"), column("phone", Text))
organizations = table("organizations", column("id"), column("kobo_token", Text))
# Mot de passe du serveur SMTP propre à une organisation.
mail_settings = table(
    "org_mail_settings",
    column("id"),
    column("smtp_password", Text),
    column("oauth_refresh_token", Text),
)


async def _rotate_column(
    session: Any,
    tbl: Any,
    name: str,
    index_name: str | None,
    old_key: str,
    new_key: str,
    counts: dict[str, int],
) -> None:
    value_col = tbl.c[name]
    index_col = tbl.c[index_name] if index_name else None
    columns = [tbl.c.id, value_col] + ([index_col] if index_col is not None else [])
    for row in (await session.execute(select(*columns).where(value_col != ""))).all():
        stored = row[1]
        plain = crypto.read_field(stored, new_key)
        value = stored
        if plain is None or not stored.startswith(crypto.FIELD_PREFIX):
            plain = crypto.read_field(stored, old_key)
            if plain is None:
                counts["unreadable"] += 1
                continue
            value = crypto.encrypt_field(plain, new_key)
        values: dict[str, str] = {name: value}
        if index_name:
            values[index_name] = crypto.phone_index(plain, new_key)
            if value == stored and values[index_name] == row[2]:
                continue
        elif value == stored:
            continue
        await session.execute(update(tbl).where(tbl.c.id == row[0]).values(**values))
        counts["contacts"] += 1


async def rotate(old_key: str) -> dict[str, int]:
    new_key = get_settings().secret_key
    counts = {"totp": 0, "contacts": 0, "unreadable": 0}
    async with system_session() as session:
        for user in await session.scalars(select(User).where(User.totp_secret.is_not(None))):
            assert user.totp_secret is not None
            if crypto.decrypt(user.totp_secret, new_key) is not None:
                continue
            secret = crypto.decrypt(user.totp_secret, old_key)
            if secret is None:
                counts["unreadable"] += 1
                continue
            user.totp_secret = crypto.encrypt(secret, new_key)
            counts["totp"] += 1

        rows = await session.execute(
            select(feedback.c.id, feedback.c.contact, feedback.c.contact_index).where(
                feedback.c.contact != ""
            )
        )
        for entry_id, stored, stored_index in rows.all():
            plain = crypto.read_field(stored, new_key)
            value = stored
            if plain is None or not stored.startswith(crypto.FIELD_PREFIX):
                plain = crypto.read_field(stored, old_key)
                if plain is None:
                    counts["unreadable"] += 1
                    continue
                value = crypto.encrypt_field(plain, new_key)
            index = crypto.phone_index(plain, new_key)
            if value == stored and index == stored_index:
                continue
            await session.execute(
                update(feedback)
                .where(feedback.c.id == entry_id)
                .values(contact=value, contact_index=index)
            )
            counts["contacts"] += 1
        await _rotate_column(session, messages, "phone", "phone_index", old_key, new_key, counts)
        await _rotate_column(session, users, "phone", None, old_key, new_key, counts)
        for name in ("smtp_password", "oauth_refresh_token"):
            await _rotate_column(session, mail_settings, name, None, old_key, new_key, counts)
        await _rotate_column(session, organizations, "kobo_token", None, old_key, new_key, counts)
        await session.commit()
    return counts


def main() -> None:
    old_key = os.environ.get("OLD_SECRET_KEY") or getpass.getpass("Ancienne SECRET_KEY : ")
    if not old_key or old_key == get_settings().secret_key:
        sys.exit(
            "Donner l'ancienne SECRET_KEY ; la nouvelle doit déjà être dans .env (redémarrer)."
        )
    counts = asyncio.run(rotate(old_key))
    print(
        f"{counts['totp']} double(s) authentification(s) et {counts['contacts']} contact(s) "
        f"rechiffré(s) ; {counts['unreadable']} valeur(s) illisible(s) avec les deux clés."
    )


if __name__ == "__main__":
    main()
