"""Az app saját, tartós jelzői (pl. az utoljára naplózott sémaverzió)."""
from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class SystemState(Base):
    __tablename__ = "system_state"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(String(255), nullable=False)
