
import datetime
from sqlalchemy import UUID, String, TIMESTAMP, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column 
import uuid6
from db.base import Base
from core import config
class GroupRolePermissions(Base):
    __tablename__ = "group_permissions"

    id: Mapped[str] = mapped_column(UUID,default=uuid6.uuid7(),primary_key=True)
    name: Mapped[str] = mapped_column(String(255),nullable=False)
    group_id: Mapped[str] = mapped_column(UUID(as_uuid=True), ForeignKey('groups.id', ondelete="CASCADE"), nullable=False)
    group_role_id: Mapped[str] = mapped_column(UUID(as_uuid=True), ForeignKey('group_roles.id', ondelete="CASCADE"), nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[float] = mapped_column(TIMESTAMP,default=datetime.datetime.now(config.Timezone_OBJ).timestamp(),nullable=False)
    modified_at: Mapped[float | None] = mapped_column(TIMESTAMP, nullable=True, default=None)




