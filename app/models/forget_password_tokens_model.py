from sqlalchemy import Column, Boolean, UUID, ForeignKey,TIMESTAMP, TEXT
from sqlalchemy.orm import relationship
from app.db.base import Base
import uuid

class ForgetPasswordToken(Base):
    __tablename__ = 'forget_password_tokens'

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey('users.id', ondelete="CASCADE"), nullable=False)
    token = Column(TEXT, unique=True, nullable=False)
    expires_at = Column(TIMESTAMP, nullable=False)
    used = Column(Boolean, default=False, nullable=False)

    user = relationship("User", back_populates="forget_password_tokens", passive_deletes=True)