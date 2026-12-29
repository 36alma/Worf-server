from pydantic import Field
from schemas.IN.bearer import Bearer


class RegisterTokenRequest(Bearer):
    token: str = Field(..., min_length=20, max_length=255)
    device_type: str = Field(..., max_length=20)
    device_name: str = Field(..., max_length=100)


class DeactiveTokenRequest(Bearer):
    token: str = Field(..., min_length=20, max_length=255)
