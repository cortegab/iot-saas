"""FastAPI application factory.

Skeleton for Phase 0/1 — exposes health/root endpoints so the container boots,
serves OpenAPI at /docs, and gives the frontend something to call. Real modules
(auth, tenants, devices, ...) are added per docs/history/PLAN.md.
"""

from fastapi import FastAPI, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.alexa.router import router as alexa_router
from app.api_keys.router import router as api_keys_router
from app.assistant.router import router as assistant_router
from app.auth.router import router as auth_router
from app.catalog.router import router as catalog_router
from app.commands.router import router as commands_router
from app.config import settings
from app.contact.router import router as contact_router
from app.dashboards.router import router as dashboards_router
from app.devices.router import router as devices_router
from app.firmware.router import router as firmware_router
from app.i18n import locale_from_header, translate_detail
from app.ingestion.router import router as ingestion_router
from app.logging_config import configure_logging
from app.meta.router import router as meta_router
from app.notifications.router import router as notifications_router
from app.oauth.router import router as oauth_router
from app.paging import TOTAL_HEADER
from app.push.router import router as push_router
from app.readiness.router import router as readiness_router
from app.realtime.router import router as realtime_router
from app.rules.router import router as rules_router
from app.telemetry.router import router as telemetry_router
from app.tenants.router import router as tenants_router
from app.zones.router import router as zones_router

configure_logging()

app = FastAPI(title="IO Driven API", version="0.0.1")


@app.exception_handler(StarletteHTTPException)
async def _localized_http_exception(request: Request, exc: StarletteHTTPException) -> Response:
    """Error messages in the language the client shows (Accept-Language;
    DESIGN.md §11a). The fixed English messages have a Spanish version;
    anything else is sent as written."""
    if isinstance(exc.detail, str):
        exc.detail = translate_detail(
            locale_from_header(request.headers.get("accept-language")), exc.detail
        )
    return await http_exception_handler(request, exc)


# Allowed browser origins come from settings.cors_allow_origins (CORS_ALLOW_ORIGINS
# env var) — defaults to the local Next.js dev server, set to the real frontend
# origin(s) in infra/.env.prod for production.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_allow_origins_list,
    allow_methods=["*"],
    allow_headers=["*"],
    # The history feeds' total row count (app/paging.py), readable cross-origin.
    expose_headers=[TOTAL_HEADER],
    # The app (apex) calls the API (api. subdomain) cross-origin with an
    # Authorization header, so each call needs a preflight unless it's cached:
    # 2 h is the most Chrome keeps one (Starlette's default is 10 min), and
    # each preflight costs a full round trip to the VPS.
    max_age=7200,
)

app.include_router(auth_router)
app.include_router(tenants_router)
app.include_router(catalog_router)
app.include_router(devices_router)
app.include_router(firmware_router)
app.include_router(api_keys_router)
app.include_router(telemetry_router)
app.include_router(ingestion_router)
app.include_router(rules_router)
app.include_router(commands_router)
app.include_router(dashboards_router)
app.include_router(realtime_router)
app.include_router(notifications_router)
app.include_router(zones_router)
app.include_router(contact_router)
app.include_router(push_router)
app.include_router(oauth_router)
app.include_router(alexa_router)
app.include_router(assistant_router)
app.include_router(meta_router)
app.include_router(readiness_router)


@app.get("/")
async def root() -> dict[str, str]:
    return {"service": "iot-saas", "docs": "/docs"}


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
