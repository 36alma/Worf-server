from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class AttachmentSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    minutes_id: UUID
    file_id: UUID
    label: Optional[str] = None
    uploaded_by_user_id: Optional[UUID] = None
    # A csatolás időpontja (mikor került a jegyzőkönyvhöz).
    created_at: datetime
    # A csatolt fájl azonosításához: név, típus, méret és a fájl feltöltésének
    # pontos ideje (nap, óra, perc, másodperc) - ez különbözteti meg az azonos
    # nevű fájl különböző verzióit.
    original_name: Optional[str] = None
    mime_type: Optional[str] = None
    size_bytes: Optional[int] = None
    file_uploaded_at: Optional[datetime] = None
