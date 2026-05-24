import datetime
import uuid
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import UUID, Boolean, DateTime, ForeignKey, func ,Index
from db.base import Base
from uuid6 import uuid7

class FileSharesModel(Base):
    __tablename__ = "files_shares"

    id:Mapped[uuid.UUID] = mapped_column(UUID,primary_key=True,nullable=False,default=uuid7)
    file_id:Mapped[uuid.UUID] = mapped_column(UUID,ForeignKey("files.id",ondelete="CASCADE"),nullable=False,unique=True)
    shared_with_user_id: Mapped[uuid.UUID] = mapped_column(UUID,ForeignKey("users.id",ondelete="CASCADE"),nullable=False,unique=True)
    shared_by_user_id:Mapped[uuid.UUID] = mapped_column(UUID,ForeignKey("users.id"),nullable=False)
    view_permission:Mapped[bool] = mapped_column(Boolean,nullable=False,default=True)
    edit_permission:Mapped[bool] = mapped_column(Boolean,nullable=False,default=False)
    shared_at:Mapped[datetime.datetime] = mapped_column(DateTime,nullable=False,server_default=func.now())


    __table_args__ = (
        Index("idx_file_shares_user", "shared_with_user_id"),
    )