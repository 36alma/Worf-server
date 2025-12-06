from telegram.ext import Application, CommandHandler, ContextTypes
from telegram import Update
from core import config
class TelegramCore():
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