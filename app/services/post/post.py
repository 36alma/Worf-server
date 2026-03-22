from sqlalchemy.exc import SQLAlchemyError
from services.post.utils.create.post import CreatePost
from services.post.utils.delete.post import DeletePost
from services.post.utils.get.all import GetAllParameter
from services.post.utils.get.category.all_parameter import GetPostCategory
from services.post.utils.get.category.cover import PostCategoryIDCover
from services.user.utils.get.user_id_corver import UserID

from schemas.IN import CreatePost as CreatePost_Input
from schemas.IN import DeletePost as DeletePost_Input
from schemas.IN import GetPost as GetPost_Input
from schemas.IN import GetPostPanel as GetPostPanel_Input

from services.auth.token.access.accessuserid import AccessTokenUserID
from services.group.utils.get.group_id import GroupID
from services.group.utils.get.member.group_member_all_group_from_user_id import GetGroupMemberAllGroupFromUserID

from core import ValidationError,MissingPrerequisites, DatabaseError, RecordNotFoundError,logger

from db.session import SessionLocal
from models import post_model

from uuid import UUID
from typing import Literal, Optional
from datetime import datetime
from sqlalchemy import or_
import math
class PostServices():
    @classmethod
    def create_post(cls,ip:str,user_id:UUID,title:str,content:str,is_global:bool,group_id:Optional[str],category_id:UUID) -> None|UUID:
        _group_id = None
        if is_global == False and isinstance(group_id, str):
            _group_id= GroupID().decode(group_id)
        elif is_global == True and isinstance(group_id,str):
            raise ValidationError(ip=ip,message="A globális bejegyzésnek nem lehet csoporthoz kötni.")
        elif is_global == False and group_id is None:
            raise MissingPrerequisites(ip=ip,message="Ha nem globális bejegyzést hoz létre, akkor a csoport azonosítója nem lehet None.")
        return CreatePost(
            ip=ip,
            title=title,
            content=content,
            is_global=is_global,
            group_id=_group_id,
            category_id=category_id,
            author_id=user_id
        )

    @classmethod
    def delete_post(cls,ip:str,post_ids:list[UUID]):
        result:dict[UUID,Literal[True]|None] = {}
        for post_id in post_ids:
            result[post_id] = DeletePost(ip=ip,post_id=post_id)
        return result

    @classmethod
    def get_post(cls,ip:str,user_id:UUID,post_id:UUID)-> dict[str, dict[str, str | bool | datetime | None] | dict[str, UUID | str | None]] | None:
        db_post = GetAllParameter(ip=ip,post_id=post_id)
        user_groups = GetGroupMemberAllGroupFromUserID(ip=ip,user_id=user_id)
        for i in user_groups:
            if i == 
        db_post_category_name = next((i.name for i in GetPostCategory(ip=ip, post_category_id=post_id)), None)
        result: dict[str, dict[str, str | bool | datetime | None] | dict[str, UUID | str | None]] = {}
        if db_post:
            result["post"] = {
                    "title":db_post.title,
                    "content":db_post.content,
                    "is_global":db_post.is_global,
                    "group_id":GroupID().encode(db_post.group_id) if isinstance(db_post.group_id,UUID) else None,
                    "author_id":UserID().encode(db_post.author_id),
                    "created_at":db_post.created_at,
                    "updated_at":db_post.updated_at
                }
            if isinstance(db_post_category_name,str):
                result["category"] = {
                        "category_id":db_post.category_id,
                        "category_name":db_post_category_name
                    }
        logger.info(ip=ip,e=f"(POST_ID:{post_id}) (USER_ID:{user_id}) Bejegyzés sikeresen lekérdezve.")
        return result


    @classmethod
    def GetPostPanel(cls,ip:str,user_id:UUID,page_number:int,load_post_number:int) -> dict[str,list[dict[str, dict[str, str | bool | datetime | None] | dict[str, UUID | str | None]]|None]|int]|None:
        result:list[dict[str, dict[str, str | bool | datetime | None] | dict[str, UUID | str | None]]|None] = []
        if load_post_number < 0:
            raise ValidationError(ip=ip,message="A betölthető bejegyzések száma nem lehet negatív.")
        elif load_post_number > 100:
            raise ValidationError(ip=ip,message="Egy oldalon legfeljebb 100 bejegyzés kérhető le.")
        user_group: list[UUID] = GetGroupMemberAllGroupFromUserID(ip=ip,user_id=user_id)
        offset = (page_number - 1) * load_post_number
        filters = or_(post_model.Post.is_global == True,post_model.Post.group_id.in_(user_group))
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_posts = Session.query(post_model.Post).where(filters).order_by(post_model.Post.created_at.desc()).limit(load_post_number).offset(offset).all()
                    if len(db_posts) == 0:
                        raise RecordNotFoundError(ip=ip,message="A megadott oldalszámon nem található bejegyzés.")
                    total_posts = len(Session.query(post_model.Post).where(filters).all())
                    total_pages = math.ceil(total_posts / load_post_number)
            except SQLAlchemyError as exc:
                raise DatabaseError(ip=ip,message=f"Hiba történt a bejegyzések panelnézetének lekérdezése közben. HIBA: {exc}")
        for db_post in db_posts:
            result.append(cls.get_post(ip=ip,user_id=user_id,post_id=db_post.id))
        
        return {
            "posts":result,
            "total_posts": total_posts,
            "total_pages":total_pages,
            "current_page":page_number
        }
