from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import Integer, UUID, TIMESTAMP, Boolean, ForeignKey
from db.base import Base
import uuid
import datetime
from core import config
class TelegramLinkToken(Base):
    __tablename__ = 'telegram_link_tokens'

    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, index=True, default=uuid.uuid4)
    user_id: Mapped[str] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    token: Mapped[int] = mapped_column(Integer,index=True, nullable=False)
    created_at: Mapped[float] = mapped_column(TIMESTAMP, nullable=False, default=datetime.datetime.now(config.Timezone_OBJ).timestamp())
    expires_at: Mapped[float] = mapped_column(TIMESTAMP, nullable=False)
    used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    user = relationship("User", back_populates="telegram_tokens")

