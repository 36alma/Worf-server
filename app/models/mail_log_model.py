from core.config import config
from db.base import Base
from services.notifiers.structures import __all__
from sqlalchemy import UUID, ForeignKey, TIMESTAMP, Enum
from sqlalchemy.orm import Mapped,mapped_column
import uuid6
import datetime

class MailLog(Base):
    __tablename__ = "mail_logs"

    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7())
    receiver_id: Mapped[str] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    mail_type: Mapped[str] = mapped_column(Enum(*__all__, name="mail_log_enum"), nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(TIMESTAMP, nullable=False, default=datetime.datetime.now(config.Timezone_OBJ).timestamp())
