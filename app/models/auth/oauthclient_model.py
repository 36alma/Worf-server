import datetime
from typing import List, TYPE_CHECKING

from sqlalchemy import UUID, String, Text, Boolean, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from db.base import Base
import uuid

if TYPE_CHECKING:
    from models.auth.oauth_access_tokens_model import OAuthAccessToken


class OAuthClient(Base):

    __tablename__ = "oauth_clients"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    client_id: Mapped[uuid.UUID] = mapped_column(UUID(True), nullable=False, unique=True)
    secret: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    redirect: Mapped[str] = mapped_column(Text, nullable=False)
    personal_access_client: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    password_client: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(True), default=func.now(), nullable=False)

    access_tokens: Mapped[List["OAuthAccessToken"]] = relationship(
        "OAuthAccessToken",
        back_populates="client",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
