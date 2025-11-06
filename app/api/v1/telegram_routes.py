from fastapi import APIRouter
from app.core.config import config
class Telegram_Api():
    def __init__(self) -> None:
        self.app = APIRouter(prefix="/v1/telegram/",tags=["Telegram"])
        self.BOT_KEY = config.TELEGRAM_BOT_KEY
    def Main(self):
        @self.app.post("webhook")
        
        def telegram_webhook(): # pyright: ignore[reportUnusedFunction]
            pass

