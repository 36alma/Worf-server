import asyncio
import secrets
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from core import config, logger, ConfigError, AuthenticationError
from typing import Callable, Any, TypeVar, cast
from telegram import Update
from telegram.error import TelegramError as TelegramAPIError
from telegram.ext import Application, CommandHandler, ContextTypes
from schemas.IN import TelegramLinkCreate, TelegramLinkDelete
from services.telegram.link import TelegramLink as TelegramLinkService
from services.auth.token.access import AccessTokenCheck
from core.logger import redact
from utils import GetIP, GetUserId
from utils.rate_limiter import rate_limit

app = APIRouter(prefix="/v1/telegram", tags=["Telegram"])
F = TypeVar("F", bound=Callable[..., Any])


def Telegram_check(func: F) -> F:
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        if config.TELEGRAM is True:
            if config.TELEGRAM_BOT_KEY != "":
                func(*args, **kwargs)
            else:
                raise ConfigError("A TELEGRAM_BOT_KEY nincs beállítva a konfigurációban.", extra={})
        else:
            raise ConfigError("A Telegram funkció nincs engedélyezve a konfigurációban.", extra={})
    return cast(F, wrapper)


class Telegram_Api():
    def __init__(self) -> None:
        # Lazy initialization: only initialize when first needed
        self._initialized = False
        self.bot_key: str | None = None
        self.webhook_url: str | None = None
        self.ptb_app: Any = None

    def _ensure_initialized(self) -> None:
        """Initialize Telegram API if not already done."""
        if self._initialized:
            return

        if not config.TELEGRAM:
            raise ConfigError("A Telegram funkció nincs engedélyezve a konfigurációban.", extra={})

        if not hasattr(config, 'TELEGRAM_BOT_KEY') or config.TELEGRAM_BOT_KEY == "":
            raise ConfigError("A TELEGRAM_BOT_KEY nincs beállítva a konfigurációban.", extra={})

        self.bot_key = config.TELEGRAM_BOT_KEY
        self.webhook_url = f"https://{config.DOMAIN}/v1/telegram/webhook"
        self.ptb_app = Application.builder().token(self.bot_key).build()
        self.handeles()
        logger.info(True, {}, "Telegram init kész van!")
        self._initialized = True

    def handeles(self) -> None:
        if self.ptb_app is None:
            raise ConfigError("Telegram app not initialized", extra={})
        self.ptb_app.add_handler(CommandHandler(command="link", callback=self.link))
        logger.info(True, {}, "Telegram handeles kész van")

    async def link(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        message = update.message
        sender = update.effective_user
        if message is None or sender is None:  # pl. szerkesztett üzenet
            return
        if message.chat.type != "private":
            # Csoportban a kódot mások is látnák, és megelőzhetnék a felhasználót.
            await message.reply_text("Az összekapcsoláshoz privát üzenetben írj a botnak.")
            return
        code = "".join(context.args or [])
        if not code:
            await message.reply_text("Használat: /link KÓD")
            return
        try:
            # Külön szálon: a szolgáltatás szinkron adatbázis-hívást és asyncio.run()-t is használ.
            await asyncio.to_thread(TelegramLinkService(ip=True).checktoken, telegram_id=sender.id, rawsecret=code)
        except HTTPException:  # a domain kivételek naplóznak, majd HTTPException-né alakulnak
            response = ("Nem sikerült az összekapcsolás: a kód érvénytelen, lejárt vagy már felhasználták, "
                        "vagy ez a Telegram-fiók másik felhasználóhoz tartozik.")
        except Exception as exc:
            logger.error(True, {"error_type": type(exc).__name__}, "Telegram összekapcsolási hiba.")
            response = "Váratlan hiba történt, próbáld újra később."
        else:
            response = "Sikeres összekapcsolás."
        await message.reply_text(response)

    async def webhook(self, request: Request) -> Response:
        self._ensure_initialized()
        # A Telegram szerver eredetének hitelesítése a titkos header alapján.
        # Konstans idejű összehasonlítás a timing-alapú kiszivárgás elkerülésére.
        provided_secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
        if not secrets.compare_digest(provided_secret, config.TELEGRAM_WEBHOOK_SECRET):
            logger.auth(
                ip=GetIP(request),
                extra={"source": "TelegramWebhook"},
                msg="Érvénytelen vagy hiányzó X-Telegram-Bot-Api-Secret-Token header.")
            return Response(status_code=403)
        try:
            data = await request.json()
            update = Update.de_json(data, self.ptb_app.bot)
            await self.ptb_app.process_update(update)
            return Response(status_code=200)
        except Exception as e:
            logger.error(True, {"error_type": type(e).__name__}, "Telegram webhook feldolgozási hiba.")
            return Response(status_code=500)

    async def startup(self) -> None:
        self._ensure_initialized()
        if self.ptb_app is None:
            raise ConfigError("Telegram app not initialized", extra={})
        await self.ptb_app.initialize()
        try:
            await self.ptb_app.bot.set_webhook(
                url=self.webhook_url,
                secret_token=config.TELEGRAM_WEBHOOK_SECRET)
            logger.info(True, {}, f"Webhook aktív: {self.webhook_url}")
        except TelegramAPIError as exc:
            logger.error(True, {"error_type": type(exc).__name__}, "Webhook beállítás sikertelen.")

    async def shutdown(self) -> None:
        if not self._initialized or self.ptb_app is None:
            return
        await self.ptb_app.shutdown()


telegram_api = Telegram_Api()


@app.post("/webhook", dependencies=[Depends(rate_limit(60, 1))])
async def telegram_webhook(request: Request) -> Response:
    return await telegram_api.webhook(request=request)


class TelegramLinkApi():
    def __init__(self) -> None:
        self._register_routes()

    def _register_routes(self):
        @app.post("/link", dependencies=[Depends(rate_limit(10, 1))])
        # pyright: ignore[reportUnusedFunction]
        def telegram_link_create(user: TelegramLinkCreate, request: Request):
            ip = GetIP(request)
            if user.Bearer:
                atc = AccessTokenCheck(ip=ip, access_token=user.Bearer)()
                if atc:
                    user_id = GetUserId(ip=ip, access_token=user.Bearer)()
                    if user_id:
                        token = TelegramLinkService(ip=ip).createtoken(user_id=user_id)
                        return {"token": token}
                else:
                    raise AuthenticationError(
                        ip=ip, message=f"(ACCESS_TOKEN:{redact(user.Bearer)}) Telegram link token generálás elutasítva.", extra={})

        @app.delete("/link")
        # pyright: ignore[reportUnusedFunction]
        def telegram_link_delete(user: TelegramLinkDelete, request: Request):
            ip = GetIP(request)
            if user.Bearer:
                atc = AccessTokenCheck(ip=ip, access_token=user.Bearer)()
                if atc:
                    user_id = GetUserId(ip=ip, access_token=user.Bearer)()
                    if user_id:
                        TelegramLinkService(ip=ip).delete(user_id=user_id)
                        return {"status": True}
                else:
                    raise AuthenticationError(
                        ip=ip, message=f"(ACCESS_TOKEN:{redact(user.Bearer)}) Telegram leválasztás elutasítva.", extra={})


TelegramLinkApi()
