from uuid import UUID
from datetime import datetime


class PostDBSCHEMA():
    def __init__(self, *, id: UUID, title: str, content: str, is_global: bool, group_id: UUID | None,
                 category_id: UUID | None, author_id: UUID, created_at: datetime, updated_at: datetime) -> None:
        self.id = id
        self.title = title
        self.content = content
        self.is_global = is_global
        self.group_id = group_id
        self.category_id = category_id
        self.author_id = author_id
        self.created_at = created_at
        self.updated_at = updated_at
