from typing import Optional
from pydantic import Field
from schemas.IN.bearer import Bearer


class CreatePost(Bearer):
    title: str
    content: str
    is_global: bool = False
    group_id: Optional[str] = None
    category_id: str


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


class GetPost(Bearer):
    group_id: Optional[str] = None
    post_id: str = Field(
        description="Titkosított post azonosító.",
    )


class GetPostPanel(Bearer):
    group_id: Optional[str] = None
    page_number: int = Field(default=1, ge=1)
    load_post_number: int = Field(default=20, ge=1, le=100)  # SECURITY FIX: VULN-010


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
