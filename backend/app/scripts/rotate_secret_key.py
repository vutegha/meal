"""Change de SECRET_KEY sans perdre ce qui est chiffré avec elle.

Le contact des plaignants, les secrets de double authentification et l'empreinte qui permet de
retrouver un numéro dépendent de SECRET_KEY. Après avoir mis la nouvelle valeur dans `.env` et
redémarré, lancer :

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

from sqlalchemy import Text, column, select, table, update

from app.core import crypto
from app.core.config import get_settings
from app.core.db import system_session
from app.models import User

# Lecture brute : le type EncryptedText du modèle déchiffrerait avec la clé courante seulement.
feedback = table(
    "feedback_entries", column("id"), column("contact", Text), column("contact_index", Text)
)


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
