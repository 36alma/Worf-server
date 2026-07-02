from pydantic import BaseModel, ConfigDict, Field


class Bearer(BaseModel):
    # SECURITY (defense-in-depth): ismeretlen mezők tiltása a bemeneten.
    model_config = ConfigDict(extra="forbid")

    Bearer: str = Field(alias="Bearer")
    content_type: str = Field(default="application/json", alias="content-type")
