from pydantic import BaseModel, Field


class Bearer(BaseModel):
    Bearer: str = Field(alias="Bearer")
    content_type: str = Field(default="application/json", alias="content-type")
