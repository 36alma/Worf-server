from uuid import UUID
from datetime import datetime


class PostDBSCHEMA():
    def __init__(self, *, id: UUID, title: str, content: str, is_global: bool, group_id: UUID | None,
                 category_id: UUID | None, author_id: UUID, created_at: datetime, updated_at: datetime,
                 status: str = "published", is_pinned: bool = False,
                 deleted_at: datetime | None = None, deleted_by: UUID | None = None, publish_at: datetime | None = None,
                 expires_at: datetime | None = None,
                 comments_enabled: bool = True) -> None:
        self.id = id
        self.title = title
        self.status = status
        self.is_pinned = is_pinned
        self.deleted_at = deleted_at
        self.deleted_by = deleted_by
        self.publish_at = publish_at
        self.expires_at = expires_at
        self.comments_enabled = comments_enabled
        self.content = content
        self.is_global = is_global
        self.group_id = group_id
        self.category_id = category_id
        self.author_id = author_id
        self.created_at = created_at
        self.updated_at = updated_at
