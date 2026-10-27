from typing import Literal
from uuid import UUID

from services.post.post import PostServices
from services.post.utils.get.all import GetAllParameter
from services.post.utils.revision import GetRevision, ListRevisions, RevisionItem
from services.user.utils.get.user_fullname import GetUserFullName
from services.user.utils.get.user_id_corver import UserID

Scope = Literal["global", "group"]


class PostRevisionServices:
    """Bejegyzés verziótörténet. A korábbi tartalom csak a szerzőnek és a `*.modify.other` jog birtokosának látható."""

    @classmethod
    def _authorize(
        cls, *, ip: str, user_id: UUID, post_id: UUID, scope: Scope, requester_group_id: UUID | None,
    ) -> None:
        db_post = GetAllParameter(ip=ip, post_id=post_id)
        PostServices._validate_modify_scope(  # pyright: ignore[reportPrivateUsage]
            ip=ip, db_post=db_post, scope=scope, is_global=None, group_id=None,  # type: ignore[arg-type]
            requester_group_id=requester_group_id, post_id=post_id)
        PostServices._check_modify_permission(  # pyright: ignore[reportPrivateUsage]
            ip=ip, user_id=user_id, db_post=db_post, scope=scope, post_id=post_id)  # type: ignore[arg-type]

    @staticmethod
    def _present(ip: str, item: RevisionItem, with_content: bool) -> dict[str, object]:
        data: dict[str, object] = {
            "version": item.version,
            "title": item.title,
            "changed_by": None if item.changed_by is None else {
                "id": UserID().encode(item.changed_by), "name": GetUserFullName(ip=ip, user_id=item.changed_by)},
            "created_at": item.created_at,
        }
        if with_content:
            data["content"] = item.content
        return data

    @classmethod
    def list_revisions(
        cls, ip: str, user_id: UUID, post_id: UUID, page_number: int, limit: int,
        scope: Scope = "global", requester_group_id: UUID | None = None,
    ) -> dict[str, object]:
        cls._authorize(ip=ip, user_id=user_id, post_id=post_id, scope=scope, requester_group_id=requester_group_id)
        total, items = ListRevisions(ip=ip, post_id=post_id, page_number=page_number, limit=limit)
        return {
            "revisions": [cls._present(ip, item, with_content=False) for item in items],
            "total_revisions": total,
            "current_page": page_number,
        }

    @classmethod
    def get_revision(
        cls, ip: str, user_id: UUID, post_id: UUID, version: int,
        scope: Scope = "global", requester_group_id: UUID | None = None,
    ) -> dict[str, object]:
        cls._authorize(ip=ip, user_id=user_id, post_id=post_id, scope=scope, requester_group_id=requester_group_id)
        return cls._present(ip, GetRevision(ip=ip, post_id=post_id, version=version), with_content=True)

    @classmethod
    def restore_revision(
        cls, ip: str, user_id: UUID, post_id: UUID, version: int,
        scope: Scope = "global", requester_group_id: UUID | None = None,
    ) -> list[str] | None:
        """
        Visszaállítja a cím/tartalom korábbi változatát. A visszaállítás a rendes módosítási úton megy
        (jogosultság, scope), ezért a jelenlegi állapot maga is új verzióként mentődik.
        """
        revision = GetRevision(ip=ip, post_id=post_id, version=version)
        return PostServices.modify_post(
            ip=ip, user_id=user_id, post_id=post_id, scope=scope, requester_group_id=requester_group_id,
            title=revision.title, content=revision.content)
