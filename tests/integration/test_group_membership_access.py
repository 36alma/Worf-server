"""Csoporttagsághoz kötött hozzáférés valódi Postgresen: mi marad a kilépettnek, és ki nyúlhat idegen csoporthoz.

A globális jog (pl. `group.create.add.usertogroup`) nem ad hozzáférést idegen csoporthoz, a tulajdonjog pedig csoportos
fájlnál és mappánál csak a tagsággal együtt él."""
import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from search_world import SearchWorld

from core import config
from db.session import SessionLocal
from models import Files, NotificationInboxItem, group_members_models, task_category
from models.files.file_share_links import FileShareLink
from models.files.files_shares import FileSharesModel
from models.auth.oauth_access_tokens_model import OAuthAccessToken
from models.auth.oauth_refresh_tokens_model import OAuthRefreshToken
from schemas.IN import CreateAddUserToGroup, CreateGroup, DeleteRemoveUserFromGroup, GetGroup, ModifyGroupBase
from services.files import access_control
from services.files.access_control import Capability
from conf.notifiers.structures.post.post_comment_created import PostCommentCreated
from services.auth.token import Token_Class
from services.auth.token.refresh import RefreshTokenCreate
from services.notifiers.Main.recipients import ResolveRecipients
from services.notifiers.inbox.visibility import VisibleInboxClause
from services.post.post import PostServices
from services.task.task import TaskServices
from services.group import group as group_module
from services.group.utils.get.group_id import GroupID
from services.search import KINDS, SearchAll, SearchCaller, SearchFilters
from services.user.utils.get.user_id_corver import UserID

pytestmark = pytest.mark.integration

IP = "127.0.0.1"
ADMIN = "group.admin.role.management"


@pytest.fixture(scope="module")
def world():
    search_world = SearchWorld()
    yield search_world
    search_world.dispose()


@pytest.fixture(autouse=True)
def _isolation(monkeypatch):
    monkeypatch.setattr(config, "STORAGE_PROVIDER", "minio")

    async def silent() -> None:
        return None

    monkeypatch.setattr(group_module, "Notifiers", lambda **_: silent)
    monkeypatch.setattr(group_module.Group, "_Group__send_user_removed_notification", lambda *_, **__: None)


def _is_member(group_id: uuid.UUID, user_id: uuid.UUID) -> bool:
    with SessionLocal() as session:
        return access_control.is_group_member(session, group_id, user_id)


def _capabilities(file_id: uuid.UUID, user_id: uuid.UUID) -> set[Capability]:
    with SessionLocal() as session:
        return access_control.file_effective_capabilities(session, session.get(Files, file_id), user_id)


def _remove(actor_id: uuid.UUID, group_id: uuid.UUID, user_id: uuid.UUID):
    return group_module.Group().deleteremoveuserfromgroup(
        ip=IP, actor_id=actor_id, group=DeleteRemoveUserFromGroup(
            Bearer="x", group_id=GroupID().encode(group_id), user_id=UserID().encode(user_id)))


def test_leaver_keeps_nothing_from_the_group_files(world):
    me, other = world.user(), world.user()
    group = world.group("Kilépős")
    world.join(group, me)
    world.join(group, other)
    my_folder = world.folder(me, "kvarc mappa", group)
    own = world.file(me, "kvarc sajat.pdf", group)
    in_my_folder = world.file(other, "kvarc a mappamban.pdf", group, my_folder)
    shared = world.file(other, "kvarc megosztott.pdf", group)
    world.share_file(shared, other, user_id=me)
    world.add(FileShareLink(
        file_id=own, created_by_user_id=me, lookup_id=uuid.uuid4().hex, token_hash="x", permission="download"))
    private = world.file(me, "kvarc privat.pdf")
    for file_id in (own, in_my_folder, shared):
        assert Capability.DOWNLOAD in _capabilities(file_id, me)

    _remove(other, group, me)

    assert [_capabilities(file_id, me) for file_id in (own, in_my_folder, shared)] == [set(), set(), set()]
    assert Capability.DELETE in _capabilities(private, me)
    assert Capability.DOWNLOAD in _capabilities(own, other)
    result = SearchAll(
        ip=IP, caller=SearchCaller(user_id=me), query="kvarc", limit=50, offset=0,
        filters=SearchFilters(kinds=frozenset(KINDS)))
    assert [item["title"] for item in result["results"]] == ["kvarc privat.pdf"]
    with SessionLocal() as session:
        assert session.execute(select(FileSharesModel).where(FileSharesModel.shared_with_user_id == me)).first() is None
        assert session.execute(select(FileShareLink.revoked_at).where(FileShareLink.file_id == own)).scalar_one()


def test_leaver_links_on_files_shared_with_the_group_are_revoked(world):
    me, other = world.user(), world.user()
    group, still_mine = world.group("Elhagyott"), world.group("Megmaradt")
    world.join(group, me)
    world.join(group, other)
    world.join(still_mine, me)
    folder = world.folder(other, "megosztott mappa")
    world.share_folder(folder, other, group_id=group, can_share=True)
    direct, inherited, elsewhere, both = (
        world.file(other, "közvetlen.pdf"), world.file(other, "örökölt.pdf", folder_id=folder),
        world.file(other, "máshol.pdf"), world.file(other, "csoportos.pdf", group))
    world.share_file(direct, other, group_id=group, can_share=True)
    world.share_file(elsewhere, other, group_id=still_mine, can_share=True)
    # Csoportos fájlnál a másik csoporton át megmaradó megosztási jog sem tarthatja életben a linket.
    world.share_file(both, other, group_id=still_mine, can_share=True)
    private = world.file(me, "privát.pdf")

    def link(file_id: uuid.UUID, creator: uuid.UUID) -> uuid.UUID:
        return world.add(FileShareLink(
            file_id=file_id, created_by_user_id=creator, lookup_id=uuid.uuid4().hex, token_hash="x", permission="view"))

    dead = [link(file_id, me) for file_id in (direct, inherited, both)]
    alive = [link(elsewhere, me), link(private, me), link(direct, other)]

    _remove(other, group, me)

    with SessionLocal() as session:
        revoked = {row.id for row in session.execute(
            select(FileShareLink.id).where(FileShareLink.id.in_(dead + alive), FileShareLink.revoked_at.is_not(None)))}
    assert revoked == set(dead)


def test_global_permission_alone_does_not_reach_a_foreign_group(world):
    outsider, member = world.user(), world.user()
    group = world.group("Idegen")
    world.join(group, member)
    encoded = GroupID().encode(group)
    service = group_module.Group()

    calls = (
        lambda: service.createaddusertogroup(ip=IP, actor_id=outsider, group=CreateAddUserToGroup(
            Bearer="x", group_id=encoded, user_id=UserID().encode(outsider))),
        lambda: _remove(outsider, group, member),
        lambda: service.modifygroupbase(ip=IP, actor_id=outsider, group=ModifyGroupBase(
            Bearer="x", group_id=encoded, group_name="Átírva")),
        lambda: service.getgroup(ip=IP, actor_id=outsider, group=GetGroup(Bearer="x", group_id=encoded)),
    )
    for call in calls:
        with pytest.raises(Exception) as denied:
            call()
        assert getattr(denied.value, "status_code", None) == 403

    assert not _is_member(group, outsider)
    assert _is_member(group, member)


def test_member_and_group_admin_can_manage_the_group(world):
    member, admin, new_one, another = world.user(), world.user((ADMIN,)), world.user(), world.user()
    group = world.group("Kezelt")
    world.join(group, member)
    service = group_module.Group()

    for actor, user in ((member, new_one), (admin, another)):
        service.createaddusertogroup(ip=IP, actor_id=actor, group=CreateAddUserToGroup(
            Bearer="x", group_id=GroupID().encode(group), user_id=UserID().encode(user)))
        assert _is_member(group, user)


def test_non_admin_creator_becomes_member_admin_does_not(world):
    for permissions, expected in (((), True), ((ADMIN,), False)):
        creator = world.user(permissions)
        response = group_module.Group().creategroup(
            ip=IP, actor_id=creator, group=CreateGroup(Bearer="x", name=f"Új {uuid.uuid4().hex[:8]}"))
        group_id = GroupID().decode(response["group_id"])
        assert response["defaults_initialized"] is True
        assert _is_member(group_id, creator) is expected
        if expected:
            with SessionLocal() as session:
                Members = group_members_models.GroupMembers
                assert session.execute(
                    select(Members.group_role_id).where(Members.group_id == group_id)).scalar_one() is not None


def test_author_cannot_delete_group_post_after_leaving(world):
    me = world.user()
    old, other = world.group("Régi"), world.group("Másik")
    world.join(other, me)
    post = world.post("kilépős poszt", me, old)

    with pytest.raises(Exception) as denied:
        PostServices.delete_post(ip=IP, user_id=me, post_ids=[post], scope="group")
    assert getattr(denied.value, "status_code", None) == 403

    world.join(old, me)
    assert PostServices.delete_post(ip=IP, user_id=me, post_ids=[post], scope="group")


def test_group_content_notifications_need_membership(world):
    me = world.user()
    group = world.group("Értesítős")
    for target, group_id in (("csoportos", group), ("globális", None)):
        world.add(NotificationInboxItem(
            user_id=me, notification_type="PostCommentCreated", category="POST", group_id=group_id,
            title_enc=target, body_enc="-"))

    def visible() -> set[str]:
        with SessionLocal() as session:
            return set(session.execute(
                select(NotificationInboxItem.title_enc).where(
                    NotificationInboxItem.user_id == me, VisibleInboxClause(me))).scalars())

    def recipients(group_id: uuid.UUID | None) -> list[uuid.UUID]:
        notifier = PostCommentCreated(receiver_user_id=me, post_title="t", commenter_name="n", is_reply=False)
        notifier.with_context(group_id=group_id)
        return ResolveRecipients(ip=IP, message_obj=notifier, channels=["push"])().push

    assert visible() == {"globális"}
    assert recipients(group) == [] and recipients(None) == [me]
    world.join(group, me)
    assert visible() == {"globális", "csoportos"}
    assert recipients(group) == [me]


def test_task_category_and_parent_stay_inside_their_group(world):
    mine, foreign = world.group("Saját"), world.group("Idegen csoport")
    category = world.add(task_category.TaskCategory(name="titok", color="#000000", group_id=foreign))
    for kwargs in ({"task_category_id": category, "group_id": mine},
                   {"task_category_id": category, "group_id": foreign, "task_group_id": mine}):
        with pytest.raises(Exception) as denied:
            TaskServices.modify_task_category(ip=IP, name="átírva", **kwargs)
        assert getattr(denied.value, "status_code", None) in (403, 404)

    parent = world.task(foreign, "idegen szülő")
    with pytest.raises(Exception) as rejected:
        TaskServices.create_task(ip=IP, issue_key="MINE-1", summary="gyerek", group_id=mine, parent_task_id=parent)
    assert getattr(rejected.value, "status_code", None) == 404


@pytest.mark.parametrize("bound", [{"scopes": ["notification.read"]}, {"scopes": [], "client_id": uuid.uuid4()}])
def test_oauth_refresh_token_cannot_be_turned_into_a_native_token(world, bound):
    user = world.user()
    world.token(user, scope="notification.read")
    with SessionLocal() as session:
        access_id = session.execute(
            select(OAuthAccessToken.id).where(OAuthAccessToken.user_id == user)).scalar_one()
    refresh = RefreshTokenCreate(ip=IP, user_id=user, access_token_id=access_id, **bound)

    with pytest.raises(Exception) as denied:
        Token_Class(ip=IP, user=SimpleNamespace(refresh_token=refresh, client_id="x"))()
    assert getattr(denied.value, "status_code", None) == 401
    with SessionLocal() as session:
        assert session.execute(select(OAuthRefreshToken.revoked).where(OAuthRefreshToken.user_id == user)).scalar_one() is False
