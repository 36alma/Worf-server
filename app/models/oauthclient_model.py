from typing import List, TYPE_CHECKING

from sqlalchemy import UUID, String, Text, Boolean, TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base
import uuid
import datetime as dt
from app.core.config import config

if TYPE_CHECKING:
    from app.models.oauth_access_tokens_model import OAuthAccessToken

class OAuthClient(Base):

    __tablename__ = "oauth_clients"

    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    secret: Mapped[str] = mapped_column(String(255), nullable=False)
    redirect: Mapped[str] = mapped_column(Text, nullable=False)
    personal_access_client: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    password_client: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(TIMESTAMP, default=dt.datetime.now(config.Timezone_OBJ), nullable=False)

    access_tokens: Mapped[List["OAuthAccessToken"]] = relationship(
        "OAuthAccessToken",
        back_populates="client",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
