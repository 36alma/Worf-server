from fastapi import FastAPI, Response, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi_limiter import FastAPILimiter
from importlib import import_module
import re
from api.v1.auth.oauth_frontend_route import app as auth_frontend_router
from api.v1.auth.auth_routes import app as auth_router
from api.v1.telegram_routes import Telegram_Api, app as telegram_router
from api.v1.group_route import app as group_router
from api.v1.task_route import app as task_router
from api.v1.user_route import app as user_router
from api.v1.role_router import app as role_router
from contextlib import asynccontextmanager
from typing import Optional
from pathlib import Path
from core import logger, TelegramError
from core.config import config
import uvicorn
from redis.asyncio import Redis
from conf.default import LoadDefaultConfig
from alembic import command
from alembic.config import Config as AlembicConfig
global_router = import_module("api.v1.global").app
Telegram_api: Optional[Telegram_Api] = None
if config.TELEGRAM:
    Telegram_api = Telegram_Api()
else:
    logger.info(True,"Telegram integráció letiltva a konfiguráció alapján.")
redis_connection: Redis = Redis.from_url(f"redis://{config.REDIS_HOST}:{config.REDIS_PORT}",encoding="utf-8",decode_responses=True)  # pyright: ignore[reportUnknownMemberType]
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(True, "🚀 App is starting up...")
    
    # Startup
    if Telegram_api:
        await Telegram_api.startup()
    
    try:
        await FastAPILimiter.init(redis_connection)  # pyright: ignore[reportUnknownMemberType]
    except Exception as e:
        logger.error(True, f"Failed to initialize FastAPILimiter: {e}")
    
    # CODE
    yield
    
    # Shutdown
    try:
        await FastAPILimiter.close()
    except Exception as e:
        logger.error(True, f"Error closing FastAPILimiter: {e}")
    
    if Telegram_api:
        try:
            await Telegram_api.shutdown()
        except TelegramError as e:
            logger.error(True, f"Telegram shutdown error: {e}")
        except Exception as e:
            logger.error(True, f"Unexpected error during Telegram shutdown: {e}")
    
    logger.info(True, "💤 App is shutting down...")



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

# --- CORS engedélyezés (frontend eléréshez pl. localhost:3000) ---
domain = (config.DOMAIN or "").strip()
domain = re.sub(r"^https?://", "", domain, flags=re.IGNORECASE).rstrip("/")
domain = domain.split(":")[0]
domain_escaped = re.escape(domain) if domain else "localhost"

app.add_middleware(
    CORSMiddleware,
    # Accept common production and local development origins, incl. optional subdomains.
    allow_origin_regex=(
        rf"^https?://([a-zA-Z0-9-]+\.)?{domain_escaped}(:\d+)?$"
        r"|^https?://localhost(:\d+)?$"
        r"|^https?://127\.0\.0\.1(:\d+)?$"
    ),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def run_database_migrations() -> None:
    """Ensure the database schema is upgraded before default seed/config logic runs."""
    base_dir = Path(__file__).resolve().parent
    alembic_cfg = AlembicConfig(str(base_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(base_dir / "alembic"))
    command.upgrade(alembic_cfg, "head")

run_database_migrations()
LoadDefaultConfig()()
app.include_router(auth_router)
app.include_router(auth_frontend_router)
if config.TELEGRAM:
    app.include_router(telegram_router)
app.include_router(group_router)
app.include_router(task_router)
app.include_router(global_router)
app.include_router(user_router)
app.include_router(role_router)
if __name__ == "__main__":
    try:
        port = config.APP_PORT
        uvicorn.run(
            app,
            host="0.0.0.0",
            port=port,
            proxy_headers=True,
            forwarded_allow_ips="*",
        )
    except Exception as e:
        logger.error(False,e=e)
