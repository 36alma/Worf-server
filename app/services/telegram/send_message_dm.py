from telegram import Bot
from core import config
class SendMessageDM():
    def __init__(self,recipient:int,data:str) -> None:
        self.recipient = recipient
        self.data = data
        self.bot = Bot(config.TELEGRAM_BOT_KEY)

    async def main(self):
        await self.bot.send_message(chat_id=self.recipient,text=self.data)