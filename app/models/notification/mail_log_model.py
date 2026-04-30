from db.base import Base
from conf.notifiers.structures import __all__
from sqlalchemy import UUID, ForeignKey, DateTime, Enum,func
from sqlalchemy.orm import Mapped,mapped_column
import uuid6
import uuid
import datetime
class MailLog(Base):
    __tablename__ = "mail_logs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7)
    receiver_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    mail_type: Mapped[str] = mapped_column(Enum(*__all__, name="mail_log_enum"), nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, default=func.now())
