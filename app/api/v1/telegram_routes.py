from os import link
from fastapi import APIRouter, Request
from core import config, ConfigError, TelegramError
from typing import Callable, Any, TypeVar,cast
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes

app = APIRouter(prefix="/v1/telegram/",tags=["Telegram"])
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
        self.BOT_KEY = config.TELEGRAM_BOT_KEY
        self.WEBHOOK_URL = f"https://{config.DOMAIN}/v1/telegram/webhook"
        self.ptb_app = Application.builder().token(self.BOT_KEY).build()
    def handeles(self):
        self.ptb_app.add_handler(CommandHandler(command="link",callback=link))
        
    @app.post("/webhook")
    @Telegram_check
    def webhook(request: Request):
        try:
            data = await request.json()

        except Exception as e:
            raise TelegramError(str(e))

    async def link(self):
        pass

