from pydantic import Field
from schemas.IN.bearer import Bearer


class RegisterTokenRequest(Bearer):
    token: str = Field(..., min_length=20)
    device_type: str
    device_name: str


class DeactiveTokenRequest(Bearer):
    token: str = Field(..., min_length=20)
