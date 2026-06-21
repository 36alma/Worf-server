from fastapi import APIRouter, Request, Response
from core import config, logger, ConfigError
from typing import Callable, Any, TypeVar, cast, Optional
from telegram import Update, Message
from telegram.error import TelegramError as TelegramAPIError
from telegram.ext import Application, CommandHandler, ContextTypes

app = APIRouter(prefix="/v1/telegram", tags=["Telegram"])
F = TypeVar("F", bound=Callable[...,Any])

def Telegram_check(func: F)-> F:
    def wrapper(*args: Any,**kwargs:Any) -> Any:
        if config.TELEGRAM is True:
            if config.TELEGRAM_BOT_KEY != "":
                func(*args,**kwargs)
            else:
                raise ConfigError("A TELEGRAM_BOT_KEY nincs beállítva a konfigurációban.")
        else:
            raise ConfigError("A Telegram funkció nincs engedélyezve a konfigurációban.")
    return cast(F,wrapper)
            

class Telegram_Api():
    def __init__(self) -> None:
        # Lazy initialization: only initialize when first needed
        self._initialized = False
        self.BOT_KEY: Optional[str] = None
        self.WEBHOOK_URL: Optional[str] = None
        self.ptb_app: Optional[Application] = None

    def _ensure_initialized(self) -> None:
        """Initialize Telegram API if not already done."""
        if self._initialized:
            return
            
        if not config.TELEGRAM:
            raise ConfigError("A Telegram funkció nincs engedélyezve a konfigurációban.")
        
        if not hasattr(config, 'TELEGRAM_BOT_KEY') or config.TELEGRAM_BOT_KEY == "":
            raise ConfigError("A TELEGRAM_BOT_KEY nincs beállítva a konfigurációban.")
        
        self.BOT_KEY = config.TELEGRAM_BOT_KEY
        self.WEBHOOK_URL = f"https://{config.DOMAIN}/v1/telegram/webhook"
        self.ptb_app = Application.builder().token(self.BOT_KEY).build()
        self.handeles()
        logger.info(True,"Telegram init kész van!")
        self._initialized = True

    def handeles(self) -> None:
        if self.ptb_app is None:
            raise ConfigError("Telegram app not initialized")
        self.ptb_app.add_handler(CommandHandler(command="link",callback=self.link))
        logger.info(True,"Telegram handeles kész van")

    async def link(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if context.args:
            code = "".join(context.args)
            response = f"Sikereses mejött a kód: {code}"
        else:
            response = "Hiba történt"
        message = cast(Message,update.message) 
        await message.reply_text(response)
       
     
    async def webhook(self,request: Request) -> Response:
        self._ensure_initialized()
        try:
            data = await request.json()
            update = Update.de_json(data, self.ptb_app.bot)
            await self.ptb_app.process_update(update)
            return Response(status_code=200)
        except Exception as e:
            print(f"Hiba: {e}")
            return Response(status_code=500)
        
    async def startup(self) -> None:
        self._ensure_initialized()
        if self.ptb_app is None:
            raise ConfigError("Telegram app not initialized")
        await self.ptb_app.initialize()
        try:
            await self.ptb_app.bot.set_webhook(url=self.WEBHOOK_URL)
            logger.info(True,f"✅ Webhook aktív: {self.WEBHOOK_URL}")
        except TelegramAPIError as exc:
            logger.error(True,f"❌ Webhook beállítás sikertelen: {exc}")

    async def shutdown(self) -> None:
        if not self._initialized or self.ptb_app is None:
            return
        await self.ptb_app.shutdown()

telegram_api = Telegram_Api()

@app.post("/webhook")
async def telegram_webhook(request: Request) -> Response:
    return await telegram_api.webhook(request=request)
