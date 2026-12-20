from telegram import Bot
import telegram
from core import config, logger


class TelegramSendMessageDM:
    """
    Egyszerű szolgáltatás privát Telegram üzenet küldéséhez.

    Attributes:
        recipient: A címzett chat-azonosítója.
        data: A küldendő üzenet szövege.
        bot: A Telegram bot példánya a küldéshez.

    Példa:
    ```python
    send_dm = TelegramSendMessageDM(recipient=123456789, data="Teszt üzenet")
    await send_dm()
    ```
    """

    def __init__(self, recipient: int, data: str) -> None:
        self.recipient = recipient
        self.data = data
        self.bot = Bot(config.TELEGRAM_BOT_KEY)

    async def __call__(self) -> None:
        """
        Elküldi az üzenetet a megadott chat-azonosítóra, és hibákat naplóz.
        """
        try:
            await self.bot.send_message(chat_id=self.recipient, text=self.data)
        except telegram.error.TelegramError as e:
            logger.error(False, {"error_type": type(e).__name__, "error_message": str(e)}, "Sikertelen Telegram üzenet küldés.")
        except Exception as e:
            logger.error(False, {"error_type": type(e).__name__, "error_message": str(e)}, "Ismeretlen telegram hiba történt.")
