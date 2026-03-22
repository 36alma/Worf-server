from typing import Optional
from bearer import Bearer
from uuid import UUID
class CreatePost(Bearer):
    title:str
    content:str
    is_global:bool = False
    group_id: Optional[str] = None
    category_id: Optional[str] = None
    
class DeletePost(Bearer):
    post_id:list[UUID]

class ModifyPost(Bearer):
    post_id:str
    title:Optional[str] = None
    content:Optional[str] = None
    is_global:Optional[bool] = None
    group_id: Optional[str] = None
    category_id: Optional[str] = None
    author_id:Optional[str] = None

class GetPost(Bearer):
    post_id:str

class GetPostPanel(Bearer):
    page_number:int
    load_post_number:int
