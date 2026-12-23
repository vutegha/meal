import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI, Request, Response, status
from fastapi.exception_handlers import (
    http_exception_handler,
    request_validation_exception_handler,
)
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Receive, Scope, Send

from app.api import (
    accountability,
    admin,
    admin_platform,
    ai,
    auth,
    billing,
    case_studies,
    chat,
    dashboard,
    data_api,
    demo,
    drafting,
    exchange,
    executions,
    forms,
    indicator_library,
    invoicing,
    maps,
    mcp,
    meal_plan,
    messaging_admin,
    my_day,
    notifications,
    org_mail,
    org_settings,
    org_sso,
    organizations,
    periodic,
    personal_data,
    profiles,
    project_logos,
    projects,
    recordings,
    reports,
    services,
    share_links,
    showcase,
    sms,
    tasks,
    templates,
    timesheets,
    tor,
    tor_knowledge,
    translations,
)
from app.api.deps import refuse_archived_writes, refuse_outside_team
from app.core.config import get_settings
from app.core.db import SessionLocal, check_role
from app.core.observability import (
    ObservabilityMiddleware,
    init_sentry,
    metrics_payload,
    setup_logging,
)
from app.i18n import LanguageMiddleware, translate_message
from app.services import billing as billing_service
from app.services import ratelimit
from app.services.jobs import QueueUnavailable

settings = get_settings()
setup_logging()
init_sentry()
logger = logging.getLogger(__name__)


class LaunchModeMiddleware:
    """Relit le réglage « lancement gratuit » du back-office (au plus toutes les 30 s), pour que
    chaque processus de l'API applique le même."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            try:
                await billing_service.refresh_launch_mode()
            except Exception:  # base indisponible : la dernière valeur lue reste en vigueur
                logger.warning("Réglage du lancement gratuit illisible", exc_info=True)
        await self.app(scope, receive, send)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    await check_role()
    yield


# Application mobile des agents (Capacitor) : ses pages sont dans le téléphone, à ces adresses
# fixes (Android, iPhone). Elle s'identifie par jeton, jamais par cookie.
MOBILE_APP_ORIGINS = ["https://localhost", "capacitor://localhost"]
# En-têtes lus par l'interface : un navigateur les cache à une page d'une autre origine.
EXPOSED_HEADERS = [
    "X-OTP-Required",
    "X-MFA-Methods",
    "X-OTP-Email",
    "X-Email-Unverified",
    "X-Total-Count",
    "X-Personal-Fields",
    "Content-Disposition",
]

app = FastAPI(
    title=settings.app_name,
    lifespan=lifespan,
    version="0.1.0",
    # Documentation interactive fermée en production : elle décrit toute la surface de l'API.
    openapi_url=None if settings.is_production else "/api/v1/openapi.json",
    docs_url=None if settings.is_production else "/api/docs",
    redoc_url=None,
)
if settings.demo_mode:
    app.add_middleware(demo.DemoGuardMiddleware)
app.add_middleware(ObservabilityMiddleware)
app.add_middleware(LaunchModeMiddleware)
app.add_middleware(LanguageMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[*settings.cors_origins, *MOBILE_APP_ORIGINS],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=EXPOSED_HEADERS,
)


@app.exception_handler(QueueUnavailable)
async def queue_unavailable(_: Request, exc: QueueUnavailable) -> JSONResponse:
    return JSONResponse(
        {"detail": translate_message(str(exc))}, status_code=status.HTTP_503_SERVICE_UNAVAILABLE
    )


@app.exception_handler(StarletteHTTPException)
async def translated_http_exception(request: Request, exc: StarletteHTTPException) -> Response:
    """Message d'erreur dans la langue de la requête (le code le lève en français)."""
    if isinstance(exc.detail, str):
        exc.detail = translate_message(exc.detail)
    return await http_exception_handler(request, exc)


_VALUE_ERROR = "Value error, "


@app.exception_handler(RequestValidationError)
async def translated_validation_error(request: Request, exc: RequestValidationError) -> Response:
    """Messages des validateurs (« Value error, La date de fin… ») dans la langue de la requête."""
    for error in exc.errors():
        message = error.get("msg")
        if isinstance(message, str) and message.startswith(_VALUE_ERROR):
            error["msg"] = _VALUE_ERROR + translate_message(message[len(_VALUE_ERROR) :])
    return await request_validation_exception_handler(request, exc)


api = APIRouter(
    prefix="/api/v1",
    dependencies=[Depends(refuse_outside_team), Depends(refuse_archived_writes)],
)
api.include_router(auth.router)
api.include_router(billing.router)
api.include_router(organizations.router)
api.include_router(dashboard.router)
api.include_router(exchange.router)
api.include_router(notifications.router)
api.include_router(chat.router)
api.include_router(my_day.router)
api.include_router(my_day.commitments_router)
api.include_router(timesheets.router)
api.include_router(project_logos.router)
api.include_router(profiles.router)
api.include_router(org_mail.router)
api.include_router(org_mail.callback_router)
api.include_router(org_settings.router)
api.include_router(projects.router)
api.include_router(tasks.router)
api.include_router(recordings.router)
api.include_router(ai.router)
api.include_router(tor_knowledge.router)
api.include_router(tor.router)
api.include_router(meal_plan.router)
api.include_router(executions.router)
api.include_router(reports.router)
api.include_router(accountability.router)
api.include_router(periodic.router)
api.include_router(maps.boundaries)
api.include_router(maps.router)
api.include_router(share_links.router)
api.include_router(data_api.router)
api.include_router(data_api.data_router)
api.include_router(mcp.router)
api.include_router(org_sso.router)
api.include_router(share_links.public_router)
api.include_router(templates.router)
api.include_router(forms.router)
api.include_router(indicator_library.router)
api.include_router(sms.router)
api.include_router(admin.router)
api.include_router(admin_platform.router)
api.include_router(messaging_admin.router)
api.include_router(invoicing.router)
api.include_router(personal_data.router)
api.include_router(drafting.router)
api.include_router(translations.router)
api.include_router(services.public_router)
api.include_router(services.admin_router)
api.include_router(showcase.public_router)
api.include_router(demo.router)
api.include_router(showcase.admin_router)
api.include_router(case_studies.public_router)
api.include_router(case_studies.admin_router)
api.include_router(case_studies.org_router)
app.include_router(api)


@app.get("/metrics", include_in_schema=False)
async def metrics() -> Response:
    """Mesures Prometheus ; joignable seulement depuis le réseau Docker (Caddy ne le sert pas)."""
    payload, content_type = metrics_payload()
    return Response(payload, media_type=content_type)


@app.get("/.well-known/assetlinks.json", include_in_schema=False)
async def asset_links() -> list[dict[str, object]]:
    """Lien entre le site et l'application Android (Trusted Web Activity).

    Android n'ouvre l'application en plein écran, sans barre d'adresse, que si ce fichier cite
    le paquet et l'empreinte de sa clé de signature.
    """
    fingerprints = [
        f.strip().upper() for f in settings.android_sha256_fingerprints.split(",") if f.strip()
    ]
    if not fingerprints or not settings.android_package:
        return []
    return [
        {
            "relation": ["delegate_permission/common.handle_all_urls"],
            "target": {
                "namespace": "android_app",
                "package_name": settings.android_package,
                "sha256_cert_fingerprints": fingerprints,
            },
        }
    ]


@app.get("/health", tags=["système"])
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready", tags=["système"])
async def ready(response: Response) -> dict[str, str]:
    """Base et Redis joignables : pour la surveillance et le contrôle de santé de Docker."""
    checks = {"database": "ok", "redis": "ok"}
    try:
        async with SessionLocal() as session:
            await session.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001 - toute panne de la base rend le service indisponible
        logger.exception("Base de données injoignable")
        checks["database"] = "error"
    if settings.login_rate_limit_storage != "memory":
        try:
            await ratelimit.ping()
        except Exception:  # noqa: BLE001
            logger.exception("Redis injoignable")
            checks["redis"] = "error"
    else:
        checks["redis"] = "skipped"
    if "error" in checks.values():
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return checks
