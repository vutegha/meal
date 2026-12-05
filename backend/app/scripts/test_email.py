"""Essai d'envoi d'un e-mail avec les réglages SMTP du fichier .env.

    docker compose exec api python -m app.scripts.test_email vous@exemple.org

Affiche les réglages lus (sans le mot de passe), envoie un message et montre l'erreur exacte du
serveur en cas d'échec (identifiants refusés, port bloqué, certificat…).
"""

import smtplib
import sys

from app.core.config import get_settings
from app.services import mailer


def main() -> None:
    if len(sys.argv) != 2 or "@" not in sys.argv[1]:
        sys.exit("Usage : python -m app.scripts.test_email destinataire@exemple.org")
    settings = get_settings()
    print(f"SMTP_HOST     = {settings.smtp_host or '(vide : aucun e-mail ne part)'}")
    print(f"SMTP_PORT     = {settings.smtp_port}")
    print(f"SMTP_SECURITY = {settings.smtp_security} → {mailer.security()}")
    print(f"SMTP_USER     = {settings.smtp_user or '(vide : pas d’authentification)'}")
    print(f"SMTP_PASSWORD = {'(renseigné)' if settings.smtp_password else '(vide)'}")
    print(f"SMTP_FROM     = {mailer.sender() or '(vide)'}")
    if not mailer.enabled():
        sys.exit(
            "SMTP_HOST est vide : renseignez-le dans .env puis redémarrez (docker compose up -d)."
        )
    message = mailer.build(
        sys.argv[1],
        f"{settings.app_name} : essai d'envoi",
        "Cet e-mail confirme que les réglages SMTP de Trasséo fonctionnent.",
    )
    try:
        mailer.send_now(message)
    except (OSError, smtplib.SMTPException) as exc:
        sys.exit(f"Échec : {type(exc).__name__} : {exc}")
    print(f"E-mail envoyé à {sys.argv[1]}.")


if __name__ == "__main__":
    main()
