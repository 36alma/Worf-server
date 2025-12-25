from db.base import Base
from sqlalchemy import String, Boolean, UUID, TIMESTAMP,ForeignKey
from sqlalchemy.orm import Mapped, mapped_column,relationship
import uuid6
import datetime
from core import config
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from models.user_model import User
class MultifactorAuthenticationEmailCode(Base):
    __tablename__ = "multifactor_authentication_email_codes"

    id: Mapped[str] = mapped_column(UUID(True),primary_key=True,default=uuid6.uuid7())
    user_id: Mapped[str] = mapped_column(UUID(True),ForeignKey("users.id",ondelete="CASCADE"),nullable=False)
    code: Mapped[str] = mapped_column(String(255),nullable=False)
    expires_at: Mapped[float] = mapped_column(TIMESTAMP,nullable=False,default=(datetime.datetime.now(config.Timezone_OBJ) + datetime.timedelta(minutes=10)).timestamp())
    created_at: Mapped[float] = mapped_column(TIMESTAMP,nullable=False,default=datetime.datetime.now(config.Timezone_OBJ).timestamp())
    used: Mapped[bool] = mapped_column(Boolean,default=False,nullable=False)
    used_at: Mapped[float] = mapped_column(TIMESTAMP,nullable=True,default=None)

    user:Mapped["User"] = relationship("User",back_populates="multifactor_authentication_email_codes")