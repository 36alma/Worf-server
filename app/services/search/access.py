"""Ki mit kereshet: ez a kereső EGYETLEN jogosultsági döntéshelye.

A jogokat minden kereséskor frissen, az adatbázisból olvassuk, és a lekérdezés csak az itt engedélyezett csoportokra
és forrásokra épül fel. A nem elérhető tartalom csendben kimarad (nincs 403), a darabszámokban sem jelenik meg."""
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import Text, literal, literal_column, select, union_all
from sqlalchemy.orm import Session as OrmSession

from core import AuthenticationError, config
from models import group_members_models, groups_model, permission_model, role_permission_model, user_model
from services.auth.auth_utils import JWTTokenDecoded
from services.auth.token.access import AccessTokenUserID
from services.permissions.group_scope import GroupIdsWithPermissions

GroupMembers = group_members_models.GroupMembers
Groups = groups_model.Groups
Permission = permission_model.Permission
RolePermission = role_permission_model.RolePermission
User = user_model.User

# A találatok típusai (ezek szerepelnek az API-ban). A komment nem önálló találat: a feladatánál jelenik meg.
TASK, POST, MINUTES, FILE, GROUP = "task", "post", "minutes", "file", "group"
KINDS: tuple[str, ...] = (TASK, POST, MINUTES, FILE, GROUP)
COMMENT = "comment"

# Ugyanazok a csoportjogok, amelyeket a megfelelő olvasó végpontok is megkövetelnek.
GROUP_PERMISSIONS: dict[str, tuple[str, ...]] = {
    TASK: ("group.task.read",),
    COMMENT: ("group.task.read", "group.task.comment.read"),
    POST: ("group.post.read",),
    MINUTES: ("group.minutes.read",),
}
GLOBAL_POST_PERMISSION = "post.get.global"
GROUP_LIST_PERMISSION = "group.get.user"
# A fájloknak nincs szerepkörhöz kötött olvasási joguk (objektumonként dől el), OAuth-scope-juk viszont van.
FILE_SCOPE = "files.read"


@dataclass(frozen=True)
class SearchCaller:
    """Akinek a nevében keresünk. `scopes`: None = saját (first-party) token, amelyet csak a szerepkörei korlátoznak;
    külső (OAuth) kliens tokenjénél a megadott scope-ok, és ezeken túl semmi sem kereshető."""
    user_id: UUID
    scopes: frozenset[str] | None = None

    def allows(self, *permissions: str) -> bool:
        return self.scopes is None or self.scopes.issuperset(permissions)


@dataclass(frozen=True)
class GroupInfo:
    name: str
    words: tuple[str, ...]  # a név normalizált szavai


@dataclass(frozen=True)
class SearchAccess:
    """Egy hívó keresési jogai a kérés pillanatában."""
    user_id: UUID
    groups: dict[UUID, GroupInfo]  # a saját csoportjai: más csoport neve sosem kerülhet a válaszba
    readable: dict[str, frozenset[UUID]]  # forrás -> csoportok, ahol megvan hozzá az összes szükséges jog
    global_posts: bool
    own_groups: bool
    files: bool


def CallerFromToken(ip: str, access_token: str) -> SearchCaller:
    """A token tulajdonosa és scope-ja. Az `AccessTokenUserID` ellenőrzi a token érvényességét és visszavonását.
    Olvashatatlan tokennél elutasítunk: scope nélkülinek (korlátlannak) sosem tekinthetjük."""
    payload: Any = JWTTokenDecoded(ip=ip, token=access_token)
    if not payload:
        raise AuthenticationError(ip=ip, message="A hozzáférési token érvénytelen.", extra={})
    user_id = AccessTokenUserID(ip=ip, access_token=access_token)
    if payload.get("client_id") is None:
        return SearchCaller(user_id=user_id)
    return SearchCaller(user_id=user_id, scopes=frozenset(str(payload.get("scope") or "").split()))


def _own_groups(Session: OrmSession, user_id: UUID) -> dict[UUID, GroupInfo]:
    statement = (
        select(Groups.id, Groups.name, literal_column("groups.search_title", Text))
        .join(GroupMembers, GroupMembers.group_id == Groups.id)
        .join(User, User.id == GroupMembers.user_id)
        .where(User.id == user_id, User.is_active.is_(True))
    )
    return {
        group_id: GroupInfo(name=name, words=tuple(normalized.split()))
        for group_id, name, normalized in Session.execute(statement).tuples()
    }


def _readable_groups(Session: OrmSession, caller: SearchCaller) -> dict[str, frozenset[UUID]]:
    wanted = {source: names for source, names in GROUP_PERMISSIONS.items() if caller.allows(*names)}
    found: dict[str, set[UUID]] = {source: set() for source in GROUP_PERMISSIONS}
    if wanted:
        permitted = {source: GroupIdsWithPermissions(caller.user_id, names).subquery() for source, names in wanted.items()}
        statement = union_all(*(select(literal(source), groups.c.group_id) for source, groups in permitted.items()))
        for source, group_id in Session.execute(statement).tuples():
            found[source].add(group_id)
    return {source: frozenset(group_ids) for source, group_ids in found.items()}


def _global_permissions(Session: OrmSession, user_id: UUID) -> set[str]:
    statement = (
        select(Permission.name)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .join(User, User.role_id == RolePermission.role_id)
        .where(
            User.id == user_id, User.is_active.is_(True),
            Permission.name.in_((GLOBAL_POST_PERMISSION, GROUP_LIST_PERMISSION)))
    )
    return set(Session.execute(statement).scalars())


def LoadAccess(Session: OrmSession, caller: SearchCaller) -> SearchAccess:
    """A hívó összes keresési joga. A fájlok és a jegyzőkönyvek végpontjai csak beállított fájltárolóval élnek
    (`main.py`), ezért anélkül a kereső sem ad vissza megnyithatatlan találatot."""
    storage = config.STORAGE_PROVIDER in ("minio", "s3", "r2")
    readable = _readable_groups(Session, caller)
    if not storage:
        readable[MINUTES] = frozenset()
    granted = _global_permissions(Session, caller.user_id)
    return SearchAccess(
        user_id=caller.user_id,
        groups=_own_groups(Session, caller.user_id),
        readable=readable,
        global_posts=GLOBAL_POST_PERMISSION in granted and caller.allows(GLOBAL_POST_PERMISSION),
        own_groups=GROUP_LIST_PERMISSION in granted and caller.allows(GROUP_LIST_PERMISSION),
        files=storage and caller.allows(FILE_SCOPE),
    )
