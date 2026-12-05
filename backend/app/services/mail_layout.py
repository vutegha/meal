"""Mise en page HTML commune des e-mails de Trasséo.

Chaque e-mail reste écrit en texte simple (lisible partout, et c'est ce que vérifient les
tests) ; `render` en tire une version HTML aux couleurs de Trasséo, jointe en alternative :
- l'en-tête porte le logo de Trasséo (icône jointe à l'e-mail) et son nom ;
- « Bonjour … » ouvre le message, « L'équipe … » le signe en pied de carte ;
- un lien seul sur sa ligne, ou « Libellé : lien », devient un bouton ; les autres liens
  restent cliquables ;
- les lignes « 1. … » ou « - … » deviennent une liste ;
- le pied rappelle le site et « Propulsé par LED Initiatives SARL (www.ledinitiatives.com) ».
Styles en ligne et tableaux : c'est ce que les messageries (Outlook, Gmail) affichent bien.
"""

import html
import re
from pathlib import Path

from app.core.config import get_settings

# Icône « boucle MEAL » de Trasséo, jointe à l'e-mail (image intégrée, appelée par cid:) : elle
# s'affiche même quand le site n'est pas joignable (serveur local) et sans chargement externe.
LOGO = Path(__file__).resolve().parent.parent / "documents" / "assets" / "traceo-logo.png"
LOGO_CID = "traceo-logo"
BRAND = "#0f5f58"
MANGO = "#c97f18"
PUBLISHER_URL = "https://www.ledinitiatives.com"
BRAND_DARK = "#0a3d39"
BRAND_LIGHT = "#eef7f5"
TEXT = "#1e293b"
MUTED = "#64748b"
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"

_URL = re.compile(r"https?://[^\s<>\"')]+")
_ITEM = re.compile(r"^\s*(?:(\d+)[.)]|[-•*])\s+(.*)$")
_LABELLED = re.compile(r"^([^:]{2,60}?)\s*:\s*(https?://\S+)$")
_SIGNATURE = re.compile(r"^(L'équipe |The .+ team$)")

TEXTS = {
    "fr": {
        "button": "Ouvrir",
        "fallback": "Si le bouton ne fonctionne pas, copiez ce lien dans votre navigateur :",
        "footer": "Cet e-mail vous est envoyé par {app}, l'outil de suivi-évaluation de vos "
        "projets.",
        "powered": "Propulsé par",
    },
    "en": {
        "button": "Open",
        "fallback": "If the button does not work, copy this link into your browser:",
        "footer": "This e-mail was sent to you by {app}, the monitoring and evaluation tool "
        "for your projects.",
        "powered": "Powered by",
    },
}

# Libellé du bouton selon le lien : plus parlant qu'« Ouvrir ».
BUTTONS = {
    "fr": (
        ("verify-email", "Confirmer mon adresse"),
        ("reset-password", "Choisir mon mot de passe"),
        ("forgot-password", "Choisir un nouveau mot de passe"),
        ("/ma-journee", "Voir ma journée"),
        ("/notifications", "Voir mes alertes"),
        ("/back-office", "Ouvrir le back-office"),
        ("/login", "Me connecter"),
        ("/orgs/", "Ouvrir mon espace"),
    ),
    "en": (
        ("verify-email", "Confirm my address"),
        ("reset-password", "Choose my password"),
        ("forgot-password", "Choose a new password"),
        ("/ma-journee", "See my day"),
        ("/notifications", "See my alerts"),
        ("/back-office", "Open the back office"),
        ("/login", "Sign in"),
        ("/orgs/", "Open my workspace"),
    ),
}


def language_of(body: str) -> str:
    first = body.lstrip()[:20].lower()
    return "en" if first.startswith(("hello", "hi ", "dear")) else "fr"


def _inline(text: str) -> str:
    """Échappe le texte et rend ses liens cliquables."""
    out, last = [], 0
    for match in _URL.finditer(text):
        out.append(html.escape(text[last : match.start()]))
        url = html.escape(match.group(0), quote=True)
        out.append(f'<a href="{url}" style="color:{BRAND};word-break:break-all">{url}</a>')
        last = match.end()
    out.append(html.escape(text[last:]))
    return "".join(out)


def _button(url: str, language: str, label: str = "") -> str:
    for needle, text in BUTTONS[language]:
        if needle in url:
            label = text
            break
    label = label or TEXTS[language]["button"]
    href = html.escape(url, quote=True)
    return (
        '<table role="presentation" cellpadding="0" cellspacing="0" style="margin:8px 0 4px">'
        f'<tr><td style="border-radius:8px;background:{BRAND}">'
        f'<a href="{href}" style="display:inline-block;padding:12px 22px;font-family:{FONT};'
        'font-size:15px;font-weight:600;color:#ffffff;text-decoration:none;border-radius:8px">'
        f"{html.escape(label)}</a></td></tr></table>"
        f'<p style="margin:6px 0 16px;font-size:12px;line-height:18px;color:{MUTED}">'
        f"{html.escape(TEXTS[language]['fallback'])}<br>"
        f'<a href="{href}" style="color:{BRAND};word-break:break-all">{href}</a></p>'
    )


def _paragraph(lines: list[str], language: str) -> str:
    """Un paragraphe du texte : phrases, liste, ou lien seul (bouton)."""
    parts: list[str] = []
    text: list[str] = []
    items: list[tuple[str | None, str]] = []

    def flush_text() -> None:
        if text:
            parts.append(
                f'<p style="margin:0 0 16px;font-size:15px;line-height:24px;color:{TEXT}">'
                + "<br>".join(_inline(line) for line in text)
                + "</p>"
            )
            text.clear()

    def flush_items() -> None:
        if items:
            tag = "ol" if items[0][0] else "ul"
            parts.append(
                f'<{tag} style="margin:0 0 16px;padding-left:22px;font-size:15px;'
                f'line-height:24px;color:{TEXT}">'
                + "".join(f'<li style="margin:0 0 6px">{_inline(i[1])}</li>' for i in items)
                + f"</{tag}>"
            )
            items.clear()

    for line in lines:
        stripped = line.strip()
        item = _ITEM.match(line)
        labelled = _LABELLED.match(stripped)
        if _URL.fullmatch(stripped):
            flush_text()
            flush_items()
            parts.append(_button(stripped, language))
        elif labelled and not item:
            # « Votre espace : https://… » : le libellé devient celui du bouton.
            flush_text()
            flush_items()
            parts.append(_button(labelled.group(2), language, labelled.group(1)))
        elif item:
            flush_text()
            items.append((item.group(1), item.group(2)))
        else:
            flush_items()
            text.append(stripped)
    flush_text()
    flush_items()
    return "".join(parts)


def render(subject: str, body: str, language: str | None = None) -> str:
    settings = get_settings()
    language = language if language in TEXTS else language_of(body)
    t = TEXTS[language]
    blocks = [b.split("\n") for b in re.split(r"\n\s*\n", body.strip()) if b.strip()]
    signature = ""
    if blocks and _SIGNATURE.match(blocks[-1][0].strip()):
        signature = "<br>".join(html.escape(line.strip()) for line in blocks.pop())
    content = "".join(_paragraph(block, language) for block in blocks)
    site = settings.public_url.rstrip("/")
    app = html.escape(settings.app_name)
    sign = (
        f'<p style="margin:8px 0 0;padding-top:16px;border-top:1px solid #e2e8f0;'
        f'font-size:15px;line-height:22px;color:{TEXT};font-weight:600">{signature}</p>'
        if signature
        else ""
    )
    table = 'role="presentation" width="100%" cellpadding="0" cellspacing="0"'
    home = html.escape(site)
    name = settings.app_name
    # « Trasséo » comme sur le site : le é en mangue.
    accent = name.find("é")
    wordmark = (
        html.escape(name[:accent])
        + f'<span style="color:{MANGO}">é</span>'
        + html.escape(name[accent + 1 :])
        if accent > 0
        else app
    )
    header = (
        f'<tr><td style="background:#ffffff;border-top:5px solid {BRAND};'
        f"border-radius:12px 12px 0 0;padding:18px 28px;border-bottom:1px solid #d3ece8;"
        f'border-left:1px solid #d3ece8;border-right:1px solid #d3ece8;font-family:{FONT}">'
        f'<a href="{home}" style="text-decoration:none;color:{BRAND};font-size:24px;'
        'font-weight:800;letter-spacing:-.3px">'
        f'<img src="cid:{LOGO_CID}" width="36" height="36" alt="" style="vertical-align:middle;'
        f'border:0;border-radius:9px;margin-right:10px">'
        f'<span style="vertical-align:middle">{wordmark}</span></a></td></tr>'
    )
    card = (
        f'<tr><td style="background:#ffffff;padding:28px;font-family:{FONT};'
        f'border-left:1px solid #d3ece8;border-right:1px solid #d3ece8">{content}{sign}</td></tr>'
    )
    footer = (
        f'<tr><td style="background:{BRAND_DARK};border-radius:0 0 12px 12px;padding:16px 28px;'
        f'font-family:{FONT};font-size:12px;line-height:18px;color:#cbd5e1">'
        f"{html.escape(t['footer'].format(app=settings.app_name))}<br>"
        f'<a href="{home}" style="color:#a9d9d2">{html.escape(site.split("://")[-1])}</a>'
        f' · {html.escape(t["powered"])} LED Initiatives SARL (<a href="{PUBLISHER_URL}" '
        f'style="color:#a9d9d2">www.ledinitiatives.com</a>)</td></tr>'
    )
    return (
        f'<!DOCTYPE html><html lang="{language}"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{html.escape(subject)}</title></head>"
        f'<body style="margin:0;padding:0;background:{BRAND_LIGHT}">'
        f'<div style="display:none;max-height:0;overflow:hidden">{html.escape(subject)}</div>'
        f'<table {table} style="background:{BRAND_LIGHT}"><tr>'
        '<td align="center" style="padding:24px 12px">'
        f'<table {table} style="max-width:600px">{header}{card}{footer}</table>'
        "</td></tr></table></body></html>"
    )
