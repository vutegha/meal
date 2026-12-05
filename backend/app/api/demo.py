"""Version de démonstration : informations publiques et garde-fous.

La démonstration tourne sur sa propre base (services `*-demo` de docker-compose, DEMO_MODE=true)
avec un compte partagé dont l'adresse et le mot de passe sont publics. Les actions qui
priveraient les autres visiteurs de la démo (mot de passe, double authentification, suppression
du compte ou de l'espace, droits des membres, paiements) y sont refusées ; tout le reste
fonctionne comme dans la version commerciale, et la base est remise à zéro chaque nuit.
"""

import re

from fastapi import APIRouter, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from app.core.config import get_settings
from app.i18n import translate_message

router = APIRouter(prefix="/public", tags=["site public"])

DEMO_BLOCKED = "Cette action n'est pas disponible dans la version de démonstration."

_ID = r"[^/]+"
# (méthodes, chemin) refusés en démonstration. La démo est complète (règle de Serge,
# 2026-12-05) : tout est ouvert, sauf ce qui priverait les visiteurs suivants du compte partagé
# (mot de passe, double authentification, suppression du compte, fermeture de l'espace) et le
# back-office. Les e-mails, SMS et WhatsApp y sont simulés (docker-compose, `demo-env`) et la
# base revient à zéro chaque nuit. Le rôle et l'accès du compte de démonstration lui-même sont
# protégés dans les routes des membres (`protect_demo_account`).
BLOCKED: list[tuple[set[str], re.Pattern[str]]] = [
    (
        {"POST"},
        re.compile(
            r"/api/v1/auth/(register|logout-all|password(/forgot|/reset)?|totp/.+|email-code|email-otp/.+|passkeys(/.+)?|me/delete)"
        ),
    ),
    ({"POST"}, re.compile(rf"/api/v1/orgs/{_ID}/close")),
    ({"POST", "PATCH", "PUT", "DELETE"}, re.compile(r"/api/v1/admin/.*")),
]


def is_blocked(method: str, path: str) -> bool:
    return any(method in methods and pattern.fullmatch(path) for methods, pattern in BLOCKED)


class DemoGuardMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if is_blocked(request.method, request.url.path):
            return JSONResponse(
                {"detail": translate_message(DEMO_BLOCKED)},
                status_code=status.HTTP_403_FORBIDDEN,
            )
        return await call_next(request)


class DemoInfo(BaseModel):
    # Cette instance est la démonstration (bandeau, identifiants sur la page de connexion).
    enabled: bool
    # Adresse de la démonstration (vide : le site la déduit de sa propre adresse).
    url: str
    email: str | None = None
    password: str | None = None
    reset_hour_utc: int | None = None


@router.get("/demo", response_model=DemoInfo)
async def demo_info() -> DemoInfo:
    settings = get_settings()
    if not settings.demo_mode:
        return DemoInfo(enabled=False, url=settings.demo_url)
    return DemoInfo(
        enabled=True,
        url=settings.demo_url,
        email=settings.demo_email,
        password=settings.demo_password,
        reset_hour_utc=settings.demo_reset_hour,
    )


def protect_demo_account(user_email: str) -> None:
    """Démonstration : le compte partagé garde son rôle et son accès (sinon le visiteur suivant
    trouverait un espace fermé)."""
    settings = get_settings()
    if settings.demo_mode and user_email.lower() == settings.demo_email.lower():
        from fastapi import HTTPException

        raise HTTPException(status.HTTP_403_FORBIDDEN, DEMO_BLOCKED)
