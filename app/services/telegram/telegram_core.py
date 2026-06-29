from telegram.ext import Application, CommandHandler, ContextTypes
from telegram import Update
from core import config


class TelegramCore():
    """
    Telegram Core szolgáltatás.

    Ez az osztály a Telegram botot kezeli, és a bot indítását, és a bot futtatását kezeli.

    Attributes:
        bot_token: A Telegram bot token.
        application: A Telegram bot application.
        start_handel: A start command handler.

    Példa:
    ```python
    telegram_core = TelegramCore()
    ```

    Raises:
        ConfigError: Ha a Telegram bot token nincs beállítva a konfigurációban.

    Returns:
        None
    """

    def __init__(self) -> None:
        self.bot_token = config.TELEGRAM_BOT_KEY
        self.application = Application.builder().token(self.bot_token).build()
        self.start_handel = CommandHandler("running", self.running)
        self.application.add_handler(self.start_handel)

        self.application.run_polling()

    async def running(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if update.message:
            await update.message.reply_text("A bot futt!")
        else:
            pass
