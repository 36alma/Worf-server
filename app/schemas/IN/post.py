from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, Field
from schemas.IN.bearer import Bearer


class PostLinkIn(BaseModel):
    type: Literal["task", "sprint", "minutes", "file"]
    id: str = Field(min_length=1, description="Az entitás azonosítója (a sprinté sima UUID).")


class CreatePost(Bearer):
    title: str
    content: str
    is_global: bool = False
    group_id: Optional[str] = None
    category_id: str
    status: Literal["draft", "scheduled", "published", "archived"] = "published"
    tag_ids: list[str] = Field(default_factory=list, max_length=10, description="Titkosított címke azonosítók.")
    publish_at: Optional[datetime] = Field(
        default=None, description="Időzített publikálás ideje (időzónával); `scheduled` állapothoz kötelező.")
    expires_at: Optional[datetime] = Field(
        default=None, description="Lejárat (időzónával): ekkor a publikált bejegyzés archiválódik.")
    comments_enabled: bool = Field(default=True, description="Hozzászólások engedélyezése.")
    links: list[PostLinkIn] = Field(
        default_factory=list, max_length=10, description="Kapcsolt entitások (csak csoportos bejegyzéshez).")


class DeletePost(Bearer):
    group_id: Optional[str] = None
    post_id: list[str] = Field(
        description="Titkosított post azonosítók listája.",
    )


class ModifyPost(Bearer):
    post_id: str = Field(
        description="Titkosított post azonosító.",
    )
    title: Optional[str] = None
    content: Optional[str] = None
    is_global: Optional[bool] = None
    group_id: Optional[str] = None
    category_id: Optional[str] = None
    author_id: Optional[str] = None
    status: Optional[Literal["draft", "scheduled", "published", "archived"]] = None
    tag_ids: Optional[list[str]] = Field(
        default=None, max_length=10,
        description="Teljes csere: üres lista törli a címkéket, None nem módosít.")
    publish_at: Optional[datetime] = Field(
        default=None, description="Új publikálási idő (időzónával), `scheduled` állapothoz.")
    expires_at: Optional[datetime] = Field(default=None, description="Új lejárat (időzónával).")
    clear_expires_at: bool = Field(default=False, description="True: a lejárat törlése.")
    comments_enabled: Optional[bool] = Field(default=None, description="Hozzászólások engedélyezése/tiltása.")
    links: Optional[list[PostLinkIn]] = Field(
        default=None, max_length=10, description="Teljes csere: üres lista törli a kapcsolatokat, None nem módosít.")


class RestorePost(Bearer):
    group_id: Optional[str] = None
    post_id: list[str] = Field(
        description="Titkosított post azonosítók listája.",
    )


class PurgePost(Bearer):
    group_id: Optional[str] = None
    post_id: list[str] = Field(
        description="Titkosított post azonosítók listája (csak a kukában lévők).",
    )


class ReadPost(Bearer):
    group_id: Optional[str] = None
    post_id: list[str] = Field(
        min_length=1, max_length=100,
        description="Titkosított post azonosítók listája.",
    )


class GetUnreadCount(Bearer):
    group_id: Optional[str] = None


class GetPostReaders(Bearer):
    group_id: Optional[str] = None
    post_id: str = Field(description="Titkosított post azonosító.")
    page_number: int = Field(default=1, ge=1)
    limit: int = Field(default=50, ge=1, le=100)


class CreatePostComment(Bearer):
    group_id: Optional[str] = None
    post_id: str = Field(description="Titkosított post azonosító.")
    content: str = Field(min_length=1, max_length=2000)
    parent_id: Optional[str] = Field(default=None, description="Titkosított hozzászólás azonosító, ha válasz.")


class ModifyPostComment(Bearer):
    group_id: Optional[str] = None
    comment_id: str
    content: str = Field(min_length=1, max_length=2000)


class DeletePostComment(Bearer):
    group_id: Optional[str] = None
    comment_id: str


class GetPostComments(Bearer):
    group_id: Optional[str] = None
    post_id: str = Field(description="Titkosított post azonosító.")
    page_number: int = Field(default=1, ge=1)
    limit: int = Field(default=20, ge=1, le=50)


class SetPostReaction(Bearer):
    group_id: Optional[str] = None
    post_id: str = Field(description="Titkosított post azonosító.")
    comment_id: Optional[str] = Field(default=None, description="Üresen: a bejegyzésre adott reakció.")
    emoji: Literal["like", "love", "laugh", "celebrate", "wow", "sad"]


class GetPostReactions(Bearer):
    group_id: Optional[str] = None
    post_id: str = Field(description="Titkosított post azonosító.")


class GetPostRevisions(Bearer):
    group_id: Optional[str] = None
    post_id: str = Field(description="Titkosított post azonosító.")
    page_number: int = Field(default=1, ge=1)
    limit: int = Field(default=20, ge=1, le=20)


class GetPostRevision(Bearer):
    group_id: Optional[str] = None
    post_id: str = Field(description="Titkosított post azonosító.")
    version: int = Field(ge=1)


class RestorePostRevision(GetPostRevision):
    pass


class ReviewPost(Bearer):
    group_id: Optional[str] = None
    post_id: str = Field(description="Titkosított post azonosító.")


class RejectPost(ReviewPost):
    comment: str = Field(min_length=1, max_length=1000, description="Az elutasítás indoklása.")


class GetPendingReviews(Bearer):
    group_id: Optional[str] = None
    page_number: int = Field(default=1, ge=1)
    limit: int = Field(default=20, ge=1, le=50)


class GetPostReviewSetting(Bearer):
    group_id: str


class SetPostReviewSetting(Bearer):
    group_id: str
    required: bool = Field(description="True: a csoportban a bejegyzéseket jóváhagyásra kell beküldeni.")


class PinPost(Bearer):
    group_id: Optional[str] = None
    post_id: str = Field(
        description="Titkosított post azonosító.",
    )
    pinned: bool = Field(description="True: kitűzés, False: levétel.")


class GetPost(Bearer):
    group_id: Optional[str] = None
    post_id: str = Field(
        description="Titkosított post azonosító.",
    )


class GetPostPanel(Bearer):
    group_id: Optional[str] = None
    page_number: int = Field(default=1, ge=1)
    load_post_number: int = Field(default=20, ge=1, le=100)  # SECURITY FIX: VULN-010
    status: Optional[Literal["draft", "scheduled", "published", "archived"]] = Field(
        default=None,
        description="Szűrés állapotra. Üresen: a publikált bejegyzések és a saját vázlatok/archívum.",
    )
    tag_id: Optional[str] = Field(default=None, description="Szűrés titkosított címke azonosítóra.")


class CreatePostTag(Bearer):
    group_id: Optional[str] = None
    name: str = Field(min_length=1, max_length=64)


class DeletePostTag(Bearer):
    group_id: Optional[str] = None
    tag_id: str


class GetPostTag(Bearer):
    group_id: Optional[str] = None


class CreatePostCategory(Bearer):
    group_id: Optional[str] = None
    name: str
    description: str
    created_by: Optional[str] = None


class ModifyPostCategory(Bearer):
    group_id: Optional[str] = None
    post_category_id: str
    name: Optional[str] = None
    description: Optional[str] = None
    created_by: Optional[str] = None


class DeletePostCategory(Bearer):
    group_id: Optional[str] = None
    post_category_id: str


class GetPostCategory(Bearer):
    group_id: Optional[str] = None
    post_category_id: Optional[str] = None
    name: Optional[str] = None
    description: Optional[str] = None
    created_by: Optional[str] = None
    limit: int = Field(default=50, ge=1, le=200)  # SECURITY FIX: VULN-010
