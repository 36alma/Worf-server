import datetime
from typing import TYPE_CHECKING
from sqlalchemy import Boolean, UUID, ForeignKey, TIMESTAMP, TEXT
from sqlalchemy.orm import Mapped, mapped_column, relationship
from db.base import Base
import uuid
from core import config
if TYPE_CHECKING:
    from models.user_model import User

class ForgetPasswordToken(Base):
    __tablename__ = 'forget_password_tokens'

    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[str] = mapped_column(UUID(as_uuid=True), ForeignKey('users.id', ondelete="CASCADE"), nullable=False)
    token: Mapped[str] = mapped_column(TEXT, unique=True, nullable=False)
    used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[float] = mapped_column(TIMESTAMP,nullable=False,default=datetime.datetime.now(config.Timezone_OBJ))
    expires_at: Mapped[float] = mapped_column(TIMESTAMP, nullable=False)

    user: Mapped["User"] = relationship("User", back_populates="forget_password_tokens", passive_deletes=True)
