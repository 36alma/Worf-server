from pydantic import BaseModel


class GroupCreate(BaseModel):
    message: str
