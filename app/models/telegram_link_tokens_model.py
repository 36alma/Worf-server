from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import Integer, UUID, TIMESTAMP, Boolean
from app.db.base import Base
import uuid
import datetime

class TelegramLinkToken(Base):
    __tablename__ = 'telegram_link_tokens'

    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, index=True, default=uuid.uuid4)
    user_id: Mapped[str] = mapped_column(UUID(as_uuid=True), nullable=False, foreign_key="users.id")
    token: Mapped[int] = mapped_column(Integer,index=True, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(TIMESTAMP, nullable=False, default=datetime.datetime.now)
    expires_at: Mapped[datetime.datetime] = mapped_column(TIMESTAMP, nullable=False)
    used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

