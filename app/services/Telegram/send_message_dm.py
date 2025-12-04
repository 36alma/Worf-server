from telegram import Update
from telegram.ext import ContextTypes
class SendMessageDM():
    def __init__(self,recipient:str,data:str) -> None:
        self.recipient = recipient
        self.data = data

    async def main(self,update: Update, context: ContextTypes.DEFAULT_TYPE):
        await context.bot.send_message(chat_id=self.recipient,text=self.data)
