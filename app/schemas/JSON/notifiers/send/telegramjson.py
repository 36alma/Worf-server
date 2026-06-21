from typing import Any
from pydantic import BaseModel


class TelegramJson(BaseModel):
    title: str
    template_data: list[Any]
