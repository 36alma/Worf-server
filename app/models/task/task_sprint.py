import datetime
from typing import Optional
import uuid
from db.base import Base
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import UUID, DateTime, String, text


class TaskSprint(Base):
    __tablename__ = "task_sprint"

    id: Mapped[uuid.UUID] = mapped_column(UUID(True), primary_key=True)
    group_id: Mapped[uuid.UUID] = mapped_column(UUID(True), nullable=False)
    sprint_name: Mapped[str] = mapped_column(String, nullable=False)
    sprint_goal: Mapped[Optional[str]] = mapped_column(
        String, nullable=True, server_default=text("NULL"))
    start_date: Mapped[datetime.datetime] = mapped_column(DateTime, nullable=False)
    end_date: Mapped[datetime.datetime] = mapped_column(DateTime, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime, nullable=False)
    modified_at: Mapped[Optional[datetime.datetime]] = mapped_column(
        DateTime, nullable=True, server_default=text("NULL"))
