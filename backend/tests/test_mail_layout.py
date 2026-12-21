"""Mise en page HTML des e-mails : chaque e-mail part en texte et en HTML aux couleurs Trasséo."""

import pytest

from app.services import mailer
from app.services.mail_layout import render


def test_every_email_has_an_html_version() -> None:
    body = (
        "Bonjour Amani,\n\nVotre espace est prêt.\n\nPour bien démarrer :\n1. Créez un projet.\n"
        "2. Invitez l'équipe.\n\nVotre espace : https://exemple.org/orgs/1\n\nL'équipe Trasséo"
    )
    message = mailer.build("amani@example.org", "Bienvenue sur Trasséo", body)
    assert message.is_multipart()
    text = message.get_body(preferencelist=("plain",))
    page = message.get_body(preferencelist=("html",))
    assert text is not None and page is not None
    assert text.get_content().strip() == body
    html = page.get_content()
    assert (
        "<ol" in html
        and "Ouvrir mon espace" in html
        and 'href="https://exemple.org/orgs/1"' in html
    )
    assert "L&#x27;équipe Trasséo" in html and "Propulsé par LED Initiatives SARL" in html
    assert 'href="https://www.ledinitiatives.com"' in html and "cid:traceo-logo" in html
    # Logo joint à l'e-mail, appelé par son identifiant.
    [logo] = [p for p in message.walk() if p.get_content_type() == "image/png"]
    assert logo["Content-ID"] == "<traceo-logo>" and logo.get_payload(decode=True)


def test_layout_escapes_and_detects_english() -> None:
    html = render(
        "<b>Sujet</b>",
        "Hello <script>x</script>,\n\nOpen https://exemple.org/reset-password?token=a&b=c\n\n"
        "The Trasséo team",
    )
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert 'lang="en"' in html and "Powered by LED Initiatives SARL" in html
    assert "token=a&amp;b=c" in html


def test_sender_shows_trasseo_not_the_mailbox_name(monkeypatch: pytest.MonkeyPatch) -> None:
    """SMTP_FROM sans nom (info@…) : les messageries afficheraient « info »."""
    from app.core.config import get_settings
    from app.services import mailer

    monkeypatch.setattr(get_settings(), "smtp_from", "info@ledinitiatives.com")
    message = mailer.build("a@ong.org", "Objet", "Texte")
    assert message["From"] == "Trasséo <info@ledinitiatives.com>"
    monkeypatch.setattr(get_settings(), "smtp_from", "LED <info@ledinitiatives.com>")
    assert mailer.build("a@ong.org", "Objet", "Texte")["From"] == "LED <info@ledinitiatives.com>"
