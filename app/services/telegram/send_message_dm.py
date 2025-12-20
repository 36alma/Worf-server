from telegram import Bot
import telegram
from core import config,logger
class TelegramSendMessageDM():
    def __init__(self,recipient:int,data:str) -> None:
        self.recipient = recipient
        self.data = data
        self.bot = Bot(config.TELEGRAM_BOT_KEY)

    async def __call__(self):
        try:
            await self.bot.send_message(chat_id=self.recipient,text=self.data)
        except telegram.error.TelegramError as e:
            logger.error(False,e=f"Sikertelen Telegram üzenet küldés. {e}")
        except Exception as e:
            logger.error(False,e=f"Ismeretlen telegram hiba történt. {e}")