from fastapi import FastAPI, Response, Request
from fastapi.middleware.cors import CORSMiddleware
from api.v1.auth.auth_routes import app as auth_router
from api.v1.telegram_routes import Telegram_Api, app as telegram_router
from contextlib import asynccontextmanager
from typing import Optional
from core import logger, TelegramError
from core.config import config
import uvicorn
Telegram_api: Optional[Telegram_Api] = None
if config.TELEGRAM:
    Telegram_api = Telegram_Api()
else:
    logger.info(True,"Telegram integráció letiltva a konfiguráció alapján.")

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(True,"🚀 App is starting up...")
    if Telegram_api:
        await Telegram_api.startup()
    try:
        yield
    except TelegramError:
        Response(status_code=500)
    except Exception as e:
        logger.error(True,e)
        Response(status_code=500)
    finally:
        if Telegram_api:
            await Telegram_api.shutdown()
        logger.info(True,"💤 App is shutting down...")



# --- Alkalmazás inicializálása ---
app = FastAPI(
    lifespan=lifespan,
    title="Worf API",
    description="Worf Api Server",
    version="1.0.0"
)

# --- CORS engedélyezés (frontend eléréshez pl. localhost:3000) ---
app.add_middleware(
    CORSMiddleware,
    allow_origins=[f"https://{config.DOMAIN}"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(auth_router)
if config.TELEGRAM:
    app.include_router(telegram_router)

if __name__ == "__main__":
    port = config.APP_PORT
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=port,
        proxy_headers=True,
        forwarded_allow_ips="*",
    )