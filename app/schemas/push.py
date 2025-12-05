from pydantic import BaseModel
from typing import Optional,Dict, Any
class SendRequest(BaseModel):
    token: str
    title: str = "Értesítés"
    body: str
    data: Optional[Dict[str, Any]] = None
    sound: str = "default"
