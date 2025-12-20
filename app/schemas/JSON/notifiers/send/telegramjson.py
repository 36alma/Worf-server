from typing import Any
class TelegramJson():
    def __init__(self,title:str,template_data:list[Any]) -> None:
        self.title = title
        self.template_data = template_data