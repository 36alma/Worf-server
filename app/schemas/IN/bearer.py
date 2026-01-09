from pydantic import BaseModel, Field


class Bearer(BaseModel):
    Bearer: str | None = Field(alias="Bearer")
    content_type: str = Field(default="application/json", alias="content-type")
