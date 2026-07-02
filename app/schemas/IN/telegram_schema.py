from pydantic import BaseModel
from schemas.IN.bearer import Bearer


class TelegramLink(BaseModel):
    pass


class TelegramLinkCreate(Bearer):
    pass


class TelegramLinkDelete(Bearer):
    pass
