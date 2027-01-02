from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request as StarletteRequest
from starlette.staticfiles import StaticFiles
from importlib import import_module
from pathlib import Path
import os
import secrets
from dotenv import load_dotenv
if __name__ == "__main__":
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
from api.v1.oauth.account_route import app as oauth_account_router, legacy_app as oauth_legacy_router
from api.v1.auth.auth_routes import app as auth_router
from api.v1.telegram_routes import telegram_api, app as telegram_router
from api.v1.group_route import app as group_router
from api.v1.task_route import app as task_router
from api.v1.sprint_route import app as sprint_router
from api.v1.poll_route import app as poll_router
from api.v1.vote_route import app as vote_router
from api.v1.palette_route import app as palette_router
from api.v1.dashboard_route import app as dashboard_router
from api.v1.search_route import app as search_router
from api.v1.notification_route import app as notification_router
from api.v1.user_route import app as user_router
from api.v1.role_router import app as role_router
from api.v1.push import app as push_router
from api.v1.health_route import app as health_router
from api.v1.audit_route import app as audit_router
from api.v1.security_route import app as security_router
from services.security.middleware import IpBanMiddleware
from contextlib import asynccontextmanager
from typing import Any, Callable
from core import logger, ConfigError
from core.ssl import SSLManager
from core.config import config
import uvicorn
from db.schema_check import check_audit_schema, check_schema_version
from services.audit.migrations import record_migration
from services.audit.actions import AuditAction
from services.audit.middleware import AuditContextMiddleware
from services.audit.queue import start_drain_thread
from services.audit.writer import record_done
from conf.default import LoadDefaultConfig

import sentry_sdk
from sentry_sdk.integrations.starlette import StarletteIntegration
from sentry_sdk.integrations.fastapi import FastApiIntegration
from services.scheduler import CleanupScheduler, PostPublishScheduler, ThumbnailRetryScheduler
from api.v1.mcp.route import mcp_lifespan
global_router = import_module("api.v1.global").app
if config.TELEGRAM:
    logger.info(True, {}, "Telegram integráció engedélyezve a konfiguráció alapján.")
else:
    logger.info(True, {}, "Telegram integráció letiltva a konfiguráció alapján.")
cleanup_scheduler = CleanupScheduler()
post_publish_scheduler = PostPublishScheduler()
thumbnail_retry_scheduler = ThumbnailRetryScheduler()


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(True, {}, "🚀 App épp indul...")

    async with mcp_lifespan():
        # Startup
        if config.TELEGRAM:
            try:
                await telegram_api.startup()
            except ConfigError as e:
                logger.error(True, {"error_type": type(e).__name__,"error_message": str(e)}, " Telegram konfigurációs hiba: ")
            except Exception as e:
                logger.error(True, {"error_type": type(e).__name__, "error_message": str(e)}, "Nem várt hiba a Telegram indításakor")

        cleanup_scheduler.start()
        post_publish_scheduler.start()
        if config.STORAGE_PROVIDER:
            thumbnail_retry_scheduler.start()
        logger.startup_finished()

        # CODE
        yield

        thumbnail_retry_scheduler.stop()
        post_publish_scheduler.stop()
        cleanup_scheduler.stop()

        if config.TELEGRAM:
            try:
                await telegram_api.shutdown()
            except Exception as e:
                logger.error(True, {"error_type": type(e).__name__, "error_message": str(e)}, "Nem várt hiba a Telegram leállításakor")

    logger.info(True, {}, "💤 App leállása befejeződött.")


# --- Alkalmazás inicializálása ---
app = FastAPI(
    lifespan=lifespan,
    title="Worf API",
    description="Worf Api Server",
    version="1.0.0",
    docs_url=None if config.ENV == "prod" else "/docs",
    redoc_url=None if config.ENV == "prod" else "/redoc",
    openapi_url=None if config.ENV == "prod" else "/openapi.json",
)
logger.info(True, {}, "App inicializálva")


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: StarletteRequest, call_next: Callable[..., Any]):
        nonce = secrets.token_urlsafe(16)
        request.state.csp_nonce = nonce
        response = await call_next(request)
        response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains; preload"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"

        if (config.OAUTH_ENABLED and response.status_code == 401
                and "www-authenticate" not in response.headers):
            response.headers["WWW-Authenticate"] = (
                f'Bearer resource_metadata="{config.API_URL}'
                '/.well-known/oauth-protected-resource"')

        docs_paths = ("/docs", "/redoc", "/openapi.json")
        if not request.url.path.startswith(docs_paths):
            is_oauth_page = request.url.path.startswith("/oauth/")
            style_inline = f"'nonce-{nonce}'" if is_oauth_page else "'unsafe-inline'"
            script_inline = f"'nonce-{nonce}'" if is_oauth_page else "'unsafe-inline'"
            response.headers["Content-Security-Policy"] = (
                "default-src 'none'; "
                f"style-src 'self' {style_inline} https://cdn.jsdelivr.net https://fonts.googleapis.com; "
                f"script-src 'self' {script_inline} https://cdn.jsdelivr.net; "
                "font-src 'self' https://fonts.gstatic.com https://cdn.jsdelivr.net; "
                "img-src 'self' data: https:; "
                f"connect-src 'self' {config.API_URL} https://cdn.jsdelivr.net; "
                "form-action *; "
                "frame-ancestors 'none'; "
                "base-uri 'none';"
                )

        return response


app.add_middleware(SecurityHeadersMiddleware)
logger.info(True, {}, "Security headers middleware hozzáadva")
raw_origins = os.getenv("ALLOWED_ORIGINS", "")
allowed_origins = [origin.strip() for origin in raw_origins.split(",") if origin.strip()]
logger.info(True, {}, f"Allowed origins: {allowed_origins}")
if config.ENV == "prod":
    allowed_origins = [
        origin for origin in allowed_origins
        if origin.startswith("https://")
        and "localhost" not in origin
        and "127.0.0.1" not in origin
    ]
elif not allowed_origins:
    allowed_origins = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        f"http://{config.DOMAIN}",
        f"https://{config.DOMAIN}",
    ]

if config.BAN_HMAC_KEY:
    app.add_middleware(IpBanMiddleware)  # a CORS előtt felvéve: az elutasítás is kap CORS fejlécet
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,  #
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH"],
    allow_headers=["Authorization", "Content-Type", "X-CSRF-Token"],
    expose_headers=["WWW-Authenticate"],
)
app.add_middleware(AuditContextMiddleware)
logger.info(True, {}, "CORS middleware hozzáadva")
app.mount("/static", StaticFiles(directory=os.path.join(os.path.dirname(__file__), "static")), name="static")
logger.info(True, {}, "Static files hozzáadva")


# A migrációt nem az app futtatja (lásd a `migrate` szolgáltatást): itt csak a sémaverziót ellenőrzi.
check_schema_version()
logger.info(True, {}, "Adatbázis sémaverzió rendben")
if config.AUDIT_ENABLED:
    check_audit_schema()
    start_drain_thread()
    record_migration()
    record_done(AuditAction.SYSTEM_STARTED, actor_type="system",
                details={"app_debug": config.APP_DEBUG, "open_register": config.OPEN_REGISTER})
LoadDefaultConfig()()
logger.info(True, {}, "Alapértelmezett konfigurációk betöltve")
app.include_router(health_router)
app.include_router(auth_router)
# Emailből nyíló OAuth fiók-oldalak (jelszó-visszaállítás, email-megerősítés): a natív API is
# ezekre linkel, ezért OAUTH_ENABLED-től függetlenül. A webes login csak az /oauth/authorize flow.
app.include_router(oauth_account_router)
app.include_router(oauth_legacy_router)
if config.TELEGRAM:
    app.include_router(telegram_router)
app.include_router(group_router)
app.include_router(task_router)
app.include_router(sprint_router)
app.include_router(poll_router)
app.include_router(vote_router)
app.include_router(palette_router)
app.include_router(dashboard_router)
app.include_router(search_router)
app.include_router(notification_router)
app.include_router(global_router)
app.include_router(user_router)
app.include_router(role_router)
app.include_router(push_router)
if config.AUDIT_ENABLED:
    app.include_router(audit_router)
app.include_router(security_router)
from api.v1.mcp.route import mcp_asgi_app
from starlette.routing import Route

app.router.routes.insert(0, Route("/mcp", endpoint=mcp_asgi_app, methods=["GET", "POST", "OPTIONS"]))

app.mount("/mcp", mcp_asgi_app)
if config.STORAGE_PROVIDER in ("minio", "s3", "r2"):
    from api.v1.files_route import app as files_router
    app.include_router(files_router)
    from api.v1.folders_route import app as folders_router
    app.include_router(folders_router)
    from api.v1.minutes_route import app as minutes_router
    app.include_router(minutes_router)
    try:
        from services.files.main import ObjectStorageClient
        ObjectStorageClient(timeout=5).sync_bucket_cors(allowed_origins)
        logger.info(True, {}, "Object storage bucket CORS synced")
    except Exception as e:
        logger.warning(True, {"error_type": type(e).__name__, "error_message": str(e)}, "Bucket CORS sync failed (folytatás enélkül)")
if config.OAUTH_ENABLED:
    from api.v1.oauth.token_route import app as oauth_token_router
    from api.v1.oauth.authorize_route import app as oauth_authorize_router
    from api.v1.oauth.metadata_route import app as oauth_metadata_router
    app.include_router(oauth_token_router)
    app.include_router(oauth_authorize_router)
    # saját 2FA beállítása a böngészőben
    from api.v1.oauth.security_route import app as oauth_security_router
    app.include_router(oauth_security_router)
    app.include_router(oauth_metadata_router)
    if config.OAUTH_DCR_ENABLED:
        from api.v1.oauth.register_route import app as oauth_register_router
        app.include_router(oauth_register_router)
    from api.v1.oauth.admin_route import app as oauth_admin_router
    app.include_router(oauth_admin_router)

logger.info(True, {}, "Routerek hozzáadva")
if config.SENTRY_ENABLED is True:
    sentry_sdk.init(
        dsn=config.SENTRY_DSN,
        traces_sample_rate=config.SENTRY_TRACES_SAMPLE_RATE,
        send_default_pii=config.SENTRY_SEND_DEFAULT_PII,
        integrations=[
            StarletteIntegration(
                transaction_style="endpoint",
                failed_request_status_codes={403, *range(500, 599)},
            ),
            FastApiIntegration(
                transaction_style="endpoint",
            ),]
    )

if __name__ == "__main__":
    try:
        port = config.APP_PORT
        ssl_manager = SSLManager()
        keyfile, certfile = ssl_manager.ensure_certificate()

        if keyfile and certfile:
            logger.info(True, {}, f"HTTPS mód engedélyezve a {port} porton")
        else:
            logger.info(True, {}, f"HTTP mód engedélyezve a {port} porton")
        uvicorn.run(
            app,
            host="0.0.0.0",  # nosec B104
            port=port,
            proxy_headers=True,
            forwarded_allow_ips=os.getenv("TRUSTED_PROXIES", "") or "127.0.0.1",
            ssl_keyfile=keyfile if keyfile and certfile else None,
            ssl_certfile=certfile if keyfile and certfile else None,
        )
    except Exception as e:
        logger.error(False, {"error_type": type(e).__name__, "error_message": str(e)}, "App indítása közben hiba történt")
        raise  # traceback a konzolra és nem 0 kilépési kód
