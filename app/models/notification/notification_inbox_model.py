import datetime
from enum import Enum
import uuid

import uuid6
from sqlalchemy import DateTime, ForeignKey, Index, SmallInteger, String, Text, UniqueConstraint, UUID, func
from sqlalchemy import Enum as SqlEnum
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class InboxActionStatus(Enum):
    """Az inbox-elem akciójának utoljára kiértékelt állapota. Csak gyorsítótár: a mérvadó állapotot az akció-kezelő
    minden olvasáskor és végrehajtáskor élőben számolja újra (a felhasználó jogosultsága is változhat közben)."""
    NONE = "NONE"
    PENDING = "PENDING"
    COMPLETED = "COMPLETED"
    EXPIRED = "EXPIRED"


class NotificationInboxItem(Base):
    """Alkalmazáson belüli értesítés (inbox-elem). A cím és a szöveg AES-GCM-mel titkosítva tárolódik
    (`NOTIFICATION_DATA_KEY`), a sor azonosítójához és a címzetthez kötött AAD-vel."""
    __tablename__ = "notification_inbox_items"
    __table_args__ = (
        UniqueConstraint("user_id", "dedupe_key", name="uq_notification_inbox_items_user_dedupe"),
        Index("ix_notification_inbox_items_user_created", "user_id", "created_at", "id"),
        Index("ix_notification_inbox_items_user_read", "user_id", "read_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    notification_type: Mapped[str] = mapped_column(String(64), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    # Csoport törlésekor az inbox-elemei is törlődnek (a tartalmuk a csoportról szól).
    group_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("groups.id", ondelete="CASCADE"), nullable=True, default=None, index=True)
    # Polimorf hivatkozás (esemény, task, jegyzőkönyv...): szándékosan nincs FK, a relevanciát az akció-kezelő
    # élőben ellenőrzi.
    entity_type: Mapped[str | None] = mapped_column(String(32), nullable=True, default=None)
    entity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True, default=None)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, default=None)

    title_enc: Mapped[str] = mapped_column(Text, nullable=False)
    body_enc: Mapped[str] = mapped_column(Text, nullable=False)
    # A titkosítás verziója (kulcsrotációhoz).
    enc_version: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1)

    action_kind: Mapped[str | None] = mapped_column(String(48), nullable=True, default=None)
    action_status: Mapped[InboxActionStatus] = mapped_column(
        SqlEnum(InboxActionStatus, name="inbox_action_status"), nullable=False, default=InboxActionStatus.NONE)
    action_result: Mapped[str | None] = mapped_column(String(32), nullable=True, default=None)
    # Ugyanarra a dologra (pl. egy esemény meghívására) érkező újabb értesítés a meglévő sort frissíti.
    dedupe_key: Mapped[str | None] = mapped_column(String(128), nullable=True, default=None)

    read_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(True), nullable=True, default=None)
    archived_at: Mapped[datetime.datetime | None] = mapped_column(DateTime(True), nullable=True, default=None)
    # Soft delete: a `NOTIFICATION_INBOX_TRASH_DAYS` nap után a CleanupScheduler véglegesen törli.
    deleted_at: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(True), nullable=True, default=None, index=True)
    created_at: Mapped[datetime.datetime] = mapped_column(DateTime(True), nullable=False, default=func.now())
