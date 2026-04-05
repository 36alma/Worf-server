from typing import Optional
from pydantic import Field
from schemas.IN.bearer import Bearer


class CreatePost(Bearer):
    title:str
    content:str
    is_global:bool = False
    group_id: Optional[str] = None
    category_id: str


class DeletePost(Bearer):
    group_id: Optional[str] = None
    post_id:list[str] = Field(
        description="Titkosított post azonosítók listája.",
    )


class ModifyPost(Bearer):
    post_id:str = Field(
        description="Titkosított post azonosító.",
    )
    title:Optional[str] = None
    content:Optional[str] = None
    is_global:Optional[bool] = None
    group_id: Optional[str] = None
    category_id: Optional[str] = None
    author_id:Optional[str] = None

class GetPost(Bearer):
    group_id: Optional[str] = None
    post_id:str = Field(
        description="Titkosított post azonosító.",
    )

class GetPostPanel(Bearer):
    group_id: Optional[str] = None
    page_number:int
    load_post_number:int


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
    limit: Optional[int] = None
