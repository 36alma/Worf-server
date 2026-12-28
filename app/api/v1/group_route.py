from utils import GetIP
from services.group.utils.get.group_id import GroupID
from services.user.utils.get.user_id_corver import UserID
from services.post.utils.get.category.cover import PostCategoryIDCover
from services.post.comment import PostCommentServices
from services.post.post import PostServices
from services.post.review import PostReviewServices
from services.post.revision import PostRevisionServices
from services.permissions import RequiredPermissions, RequiredGroupPermissions
from services.group import Group
from services.group.utils.get.calendar.upcoming import PageUpcomingEvents, ResolveUpcomingWindow
from services.auth.token.access import AccessTokenUserID
from core import MissingPrerequisites, ValidationError, logger
from fastapi import APIRouter, Depends, Request
from utils.rate_limiter import rate_limit
from schemas.IN import (
    CreateGroup,
    GetGroup,
    GetUserGroup,
    GetGroupUsers,
    GetGroupMissingUsersAdmin,
    GetGroups,
    DeleteGroup,
    ModifyGroupBase,
    CreateAddUserToGroup,
    DeleteRemoveUserFromGroup,
    AddGroupMemberRole,
    ModifyGroupMemberRole,
    RemoveGroupMemberRole,
    CreateGroupRole,
    GetGroupRole,
    ModifyGroupRole,
    DeleteGroupRole,
    GetAllGroupPermission,
    GetAllGroupPermissionAdmin,
    GetUserGroupPermission,
    SetGroupRoleFixedPermission,
    CreateGroupCalendar,
    GetGroupCalendar,
    ModifyGroupCalendar,
    DeleteGroupCalendar,
    CreateGroupCalendarEvent,
    GetGroupCalendarEvent,
    GetUpcomingCalendarEventsAll,
    ModifyGroupCalendarEvent,
    DeleteGroupCalendarEvent,
    SetEventRsvp,
    GetEventRsvp,
    MarkEventAttendance,
    GetEventAttendance,
    CreateEventInvitation,
    RespondEventInvitation,
    GetEventInvitation,
    GetEventParticipants,
    CreatePost,
    CreatePostCategory,
    DeletePost,
    DeletePostCategory,
    GetPost,
    GetPostCategory,
    GetPostPanel,
    PinPost,
    ReviewPost,
    RejectPost,
    GetPendingReviews,
    GetPostReviewSetting,
    SetPostReviewSetting,
    GetPostRevisions,
    GetPostRevision,
    RestorePostRevision,
    CreatePostComment,
    ModifyPostComment,
    DeletePostComment,
    GetPostComments,
    SetPostReaction,
    GetPostReactions,
    ReadPost,
    GetUnreadCount,
    GetPostReaders,
    CreatePostTag,
    DeletePostTag,
    GetPostTag,
    PurgePost,
    RestorePost,
    ModifyPost,
    ModifyPostCategory,
)
from schemas.OUT import GroupCreate
app = APIRouter(prefix="/v1/group", tags=["Group"])


class Group_Api():
    def __init__(self) -> None:
        self.GROUP = Group()
        self.POST = PostServices()
        self.COMMENT = PostCommentServices()
        self.REVISION = PostRevisionServices()
        self.REVIEW = PostReviewServices()
        self._register_group_crud_routes()
        self._register_member_routes()
        self._register_role_routes()
        self._register_permission_routes()
        self._register_admin_role_routes()
        self._register_calendar_routes()
        self._register_post_routes()
        self._register_post_category_routes()

    def _register_group_crud_routes(self):
        @app.get('/rb')
        @app.post('/create', response_model=GroupCreate, dependencies=[Depends(rate_limit(20, 5))])
        @RequiredPermissions('group.create')
        def creategroup(user: CreateGroup, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            actor_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return self.GROUP.creategroup(ip=ip, group=user, actor_id=actor_id)

        @app.post('/getusergroups', dependencies=[Depends(rate_limit(50, 1))])
        @RequiredPermissions('group.get.user')
        def getusergroup(user: GetUserGroup, request: Request):         # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return {"objs:": self.GROUP.getusergroups(ip=ip, group=user)}

        @app.post('/getgroups', dependencies=[Depends(rate_limit(70, 1))])
        @RequiredPermissions('group.get.all.group')
        def getallgroup(user: GetGroups, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return {"groups": self.GROUP.getallgroup(ip=ip)}

        @app.post('/getusers', dependencies=[Depends(rate_limit(120, 2))])
        @RequiredGroupPermissions('group.role.get')
        def getgroupusers(user: GetGroupUsers, request: Request):         # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return {"users": self.GROUP.getgroupusers(ip=ip, group=user)}

        @app.post('/admin/getusers', dependencies=[Depends(rate_limit(120, 2))])
        @RequiredPermissions('group.get.users.admin.panel')
        def getgroupusersadminpanel(user: GetGroupUsers, request: Request):         # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return {"users": self.GROUP.getgroupusers(ip=ip, group=user)}

        @app.post('/admin/getusers/notingroup', dependencies=[Depends(rate_limit(120, 2))])
        @RequiredPermissions('group.get.users.notingroup.admin.panel')
        def getgroupmissingusersadminpanel(user: GetGroupMissingUsersAdmin, request: Request):         # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return self.GROUP.getgroupmissingusersadmin(ip=ip, group=user)

        @app.post('/delete', dependencies=[Depends(rate_limit(20, 4))])
        @RequiredPermissions('group.delete.group')
        def deletegroup(user: DeleteGroup, request: Request):         # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return self.GROUP.deletegroup(ip=ip, group=user)

        @app.post('/getgroup', dependencies=[Depends(rate_limit(20, 4))])
        @RequiredPermissions('group.get.group')
        def getgroup(user: GetGroup, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            actor_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return self.GROUP.getgroup(ip=ip, group=user, actor_id=actor_id)

        @app.post('/modifygroupbase', dependencies=[Depends(rate_limit(20, 4))])
        @RequiredPermissions('group.modify.base')
        def modifygroupbase(user: ModifyGroupBase, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            actor_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return self.GROUP.modifygroupbase(ip=ip, group=user, actor_id=actor_id)

    def _register_member_routes(self):
        @app.post('/create/add/usertogroup', dependencies=[Depends(rate_limit(20, 4))])
        @RequiredPermissions('group.create.add.usertogroup')
        def createuseraddtogroup(user: CreateAddUserToGroup, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            actor_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return self.GROUP.createaddusertogroup(ip=ip, group=user, actor_id=actor_id)

        @app.post('/delete/remove/userfromgroup', dependencies=[Depends(rate_limit(20, 4))])
        @RequiredPermissions('group.delete.remove.userfromgroup')
        def deleteremoveuserfromgroup(user: DeleteRemoveUserFromGroup, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            actor_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return self.GROUP.deleteremoveuserfromgroup(ip=ip, group=user, actor_id=actor_id)

        @app.post('/member/role/modify', dependencies=[Depends(rate_limit(40, 5))])
        @RequiredGroupPermissions('group.role.modify')
        def modifymemberrole(user: ModifyGroupMemberRole, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return self.GROUP.modifygroupmemberrole(ip=ip, group=user)

    def _register_role_routes(self):
        @app.post('/role/create', dependencies=[Depends(rate_limit(30, 5))])
        @RequiredGroupPermissions('group.role.create')
        def creategrouprole(user: CreateGroupRole, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return self.GROUP.creategrouprole(ip=ip, group=user)

        @app.post('/role/get', dependencies=[Depends(rate_limit(80, 2))])
        @RequiredGroupPermissions('group.role.get')
        def getgrouprole(user: GetGroupRole, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return {"group_roles": self.GROUP.getgrouprole(ip=ip, group=user)}

        @app.post('/role/modify', dependencies=[Depends(rate_limit(30, 5))])
        @RequiredGroupPermissions('group.role.modify')
        def modifygrouprole(user: ModifyGroupRole, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return self.GROUP.modifygrouprole(ip=ip, group=user)

        @app.post('/role/delete', dependencies=[Depends(rate_limit(20, 5))])
        @RequiredGroupPermissions('group.role.delete')
        def deletegrouprole(user: DeleteGroupRole, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return self.GROUP.deletegrouprole(ip=ip, group=user)

    def _register_permission_routes(self):
        @app.post('/permission/get/all', dependencies=[Depends(rate_limit(90, 2))])
        @RequiredGroupPermissions('group.permission.get.all')
        def getallgrouppermission(user: GetAllGroupPermission, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return {"group_permissions": self.GROUP.getallgrouppermission(ip=ip)}

        @app.get('/permission')
        def getusergrouppermission(user: GetUserGroupPermission, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return self.GROUP.getusergrouppermission(ip=ip, group=user)

        @app.post('/role/permission/set/fixed', dependencies=[Depends(rate_limit(25, 5))])
        @RequiredGroupPermissions('group.role.permission.set.fixed')
        def setfixedpermissionforgrouprole(user: SetGroupRoleFixedPermission, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return self.GROUP.setfixedpermissionforgrouprole(ip=ip, group=user)

    def _register_admin_role_routes(self):
        @app.post('/admin/role/create', dependencies=[Depends(rate_limit(30, 5))])
        @RequiredPermissions('group.admin.role.management')
        def creategrouproleadmin(user: CreateGroupRole, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return self.GROUP.creategrouprole(ip=ip, group=user)

        @app.post('/admin/role/get', dependencies=[Depends(rate_limit(80, 2))])
        @RequiredPermissions('group.admin.role.management')
        def getgrouproleadmin(user: GetGroupRole, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return {"group_roles": self.GROUP.getgrouprole(ip=ip, group=user)}

        @app.post('/admin/role/modify', dependencies=[Depends(rate_limit(30, 5))])
        @RequiredPermissions('group.admin.role.management')
        def modifygrouproleadmin(user: ModifyGroupRole, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return self.GROUP.modifygrouprole(ip=ip, group=user)

        @app.post('/admin/role/delete', dependencies=[Depends(rate_limit(20, 5))])
        @RequiredPermissions('group.admin.role.management')
        def deletegrouproleadmin(user: DeleteGroupRole, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return self.GROUP.deletegrouprole(ip=ip, group=user)

        @app.post('/admin/permission/get/all', dependencies=[Depends(rate_limit(90, 2))])
        @RequiredPermissions('group.admin.role.management')
        def getallgrouppermissionadmin(user: GetAllGroupPermissionAdmin, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return {"group_permissions": self.GROUP.getallgrouppermission(ip=ip)}

        @app.post('/admin/member/role/add', dependencies=[Depends(rate_limit(40, 5))])
        @RequiredPermissions('group.admin.role.management')
        def addmemberroleadmin(user: AddGroupMemberRole, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return self.GROUP.addgroupmemberrole(ip=ip, group=user)

        @app.post('/admin/member/role/modify', dependencies=[Depends(rate_limit(40, 5))])
        @RequiredPermissions('group.admin.role.management')
        def modifymemberroleadmin(user: ModifyGroupMemberRole, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return self.GROUP.modifygroupmemberrole(ip=ip, group=user)

        @app.post('/admin/member/role/remove', dependencies=[Depends(rate_limit(40, 5))])
        @RequiredPermissions('group.admin.role.management')
        def removememberroleadmin(user: RemoveGroupMemberRole, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return self.GROUP.removegroupmemberrole(ip=ip, group=user)

        @app.post('/admin/role/permission/set/fixed', dependencies=[Depends(rate_limit(25, 5))])
        @RequiredPermissions('group.admin.role.management')
        def setfixedpermissionforgrouproleadmin(  # pyright: ignore[reportUnusedFunction]
                user: SetGroupRoleFixedPermission, request: Request):
            ip = GetIP(request)
            return self.GROUP.setfixedpermissionforgrouprole(ip=ip, group=user)

    def _register_calendar_routes(self):
        @app.post('/calendar/create', dependencies=[Depends(rate_limit(35, 5))])
        @RequiredGroupPermissions('group.calendar.write')
        def creategroupcalendar(user: CreateGroupCalendar, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return self.GROUP.creategroupcalendar(ip=ip, group=user)

        @app.post('/calendar/get', dependencies=[Depends(rate_limit(90, 2))])
        @RequiredGroupPermissions('group.calendar.read')
        # pyright: ignore[reportUnusedFunction]
        def getgroupcalendar(user: GetGroupCalendar, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return {"group_calendars": self.GROUP.getgroupcalendar(ip=ip, group=user)}

        @app.post('/calendar/upcoming/all', dependencies=[Depends(rate_limit(60, 2))])
        def getupcomingcalendareventsall(user: GetUpcomingCalendarEventsAll, request: Request):  # pyright: ignore[reportUnusedFunction]
            # Nincs group_id, ezért nem a csoport-dekorátor véd: a token ellenőrzése után a LEKÉRDEZÉS csak
            # a `group.calendar.read` ÉS `group.calendar.event.read` joggal rendelkező csoportok eseményeit
            # adja (a többi csendben kimarad); az ismétlődéseket a szerver bontja előfordulásokra.
            ip = GetIP(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            from_utc, to_utc = ResolveUpcomingWindow(ip=ip, from_at=user.from_at, to_at=user.to_at)
            return PageUpcomingEvents(
                ip=ip, user_id=user_id, from_utc=from_utc, to_utc=to_utc,
                page_number=user.page_number, load_number=user.load_number)

        @app.post('/calendar/modify', dependencies=[Depends(rate_limit(35, 5))])
        @RequiredGroupPermissions('group.calendar.write')
        def modifygroupcalendar(user: ModifyGroupCalendar, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return self.GROUP.modifygroupcalendar(ip=ip, group=user)

        @app.post('/calendar/delete', dependencies=[Depends(rate_limit(30, 5))])
        @RequiredGroupPermissions('group.calendar.write')
        def deletegroupcalendar(user: DeleteGroupCalendar, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return self.GROUP.deletegroupcalendar(ip=ip, group=user)

        @app.post('/calendar/event/create', dependencies=[Depends(rate_limit(50, 5))])
        @RequiredGroupPermissions('group.calendar.event.write')
        # pyright: ignore[reportUnusedFunction]
        def creategroupcalendarevent(user: CreateGroupCalendarEvent, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return self.GROUP.creategroupcalendarevent(ip=ip, group=user)

        @app.post('/calendar/event/get', dependencies=[Depends(rate_limit(120, 2))])
        @RequiredGroupPermissions('group.calendar.event.read')
        # pyright: ignore[reportUnusedFunction]
        def getgroupcalendarevent(user: GetGroupCalendarEvent, request: Request):  # pyright: ignore[reportUnusedFunction]  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return {"group_calendar_events": self.GROUP.getgroupcalendarevent(ip=ip, group=user)}

        @app.post('/calendar/event/modify', dependencies=[Depends(rate_limit(45, 5))])
        @RequiredGroupPermissions('group.calendar.event.write',)
        # pyright: ignore[reportUnusedFunction]
        def modifygroupcalendarevent(user: ModifyGroupCalendarEvent, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return self.GROUP.modifygroupcalendarevent(ip=ip, group=user)

        @app.post('/calendar/event/delete', dependencies=[Depends(rate_limit(45, 5))])
        @RequiredGroupPermissions('group.calendar.event.write')
        # pyright: ignore[reportUnusedFunction]
        def deletegroupcalendarevent(user: DeleteGroupCalendarEvent, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return self.GROUP.deletegroupcalendarevent(ip=ip, group=user)

        self._register_calendar_rsvp_routes()
        self._register_calendar_participants_routes()

    def _register_calendar_rsvp_routes(self):
        @app.post('/calendar/event/rsvp/set', dependencies=[Depends(rate_limit(60, 5))])
        @RequiredGroupPermissions('group.calendar.event.rsvp')
        # pyright: ignore[reportUnusedFunction]
        def seteventrsvp(user: SetEventRsvp, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return self.GROUP.seteventrsvp(ip=ip, group=user)

        @app.post('/calendar/event/rsvp/get', dependencies=[Depends(rate_limit(120, 2))])
        @RequiredGroupPermissions('group.calendar.event.rsvp')
        # pyright: ignore[reportUnusedFunction]
        def geteventrsvp(user: GetEventRsvp, request: Request):  # pyright: ignore[reportUnusedFunction]  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return {"event_rsvps": self.GROUP.geteventrsvp(ip=ip, group=user)}

        @app.post('/calendar/event/attendance/mark', dependencies=[Depends(rate_limit(40, 5))])
        @RequiredGroupPermissions('group.calendar.event.attendance.mark')
        # pyright: ignore[reportUnusedFunction]
        def markeventattendance(user: MarkEventAttendance, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return self.GROUP.markeventattendance(ip=ip, group=user)

        @app.post('/calendar/event/attendance/get', dependencies=[Depends(rate_limit(90, 2))])
        @RequiredGroupPermissions('group.calendar.event.attendance.read')
        # pyright: ignore[reportUnusedFunction]
        def geteventattendance(user: GetEventAttendance, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return {"event_attendances": self.GROUP.geteventattendance(ip=ip, group=user)}

        @app.post('/calendar/event/invite/create', dependencies=[Depends(rate_limit(30, 5))])
        @RequiredGroupPermissions('group.calendar.event.invite')
        # pyright: ignore[reportUnusedFunction]
        def createeventinvitation(user: CreateEventInvitation, request: Request):  # pyright: ignore[reportUnusedFunction]  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return self.GROUP.createeventinvitation(ip=ip, group=user)

        @app.post('/calendar/event/invite/respond', dependencies=[Depends(rate_limit(30, 5))])
        @RequiredGroupPermissions('group.calendar.event.rsvp')
        # pyright: ignore[reportUnusedFunction]
        def respondeventinvitation(user: RespondEventInvitation, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return self.GROUP.respondeventinvitation(ip=ip, group=user)

        @app.post('/calendar/event/invite/get', dependencies=[Depends(rate_limit(90, 2))])
        @RequiredGroupPermissions('group.calendar.event.invite')
        # pyright: ignore[reportUnusedFunction]
        def geteventinvitation(user: GetEventInvitation, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return {"event_invitations": self.GROUP.geteventinvitation(ip=ip, group=user)}

    def _register_calendar_participants_routes(self):
        @app.post('/calendar/event/participants/get', dependencies=[Depends(rate_limit(120, 2))])
        @RequiredGroupPermissions('group.calendar.event.rsvp')
        def geteventparticipants(user: GetEventParticipants, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return {"event_participants": self.GROUP.geteventparticipants(ip=ip, group=user)}

    def _register_post_routes(self):
        self._register_post_crud_routes()
        self._register_post_read_routes()
        self._register_post_trash_routes()
        self._register_post_pin_routes()
        self._register_post_tag_routes()
        self._register_post_read_tracking_routes()
        self._register_post_comment_routes()
        self._register_post_reaction_routes()
        self._register_post_revision_routes()
        self._register_post_review_author_routes()
        self._register_post_review_reviewer_routes()

    def _register_post_crud_routes(self):
        @app.post('/post/create', dependencies=[Depends(rate_limit(50, 5))])
        @RequiredGroupPermissions('group.post.create')
        def creategrouppost(user: CreatePost, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            if not user.category_id or not user.category_id.strip():
                raise MissingPrerequisites(ip=ip, message="A csoportos bejegyzés létrehozásához a category_id kötelező.", extra={})
            if not user.group_id or not user.group_id.strip():
                raise MissingPrerequisites(ip=ip, message="A csoportos bejegyzés létrehozásához a group_id kötelező.", extra={})
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            category_id = PostCategoryIDCover().decode(user.category_id)
            logger.debug(False, {}, "Csoportos bejegyzés létrehozása a megadott csoportban.")
            post_id = self.POST.create_post(
                ip=ip, user_id=user_id, title=user.title, content=user.content,
                is_global=False, group_id=user.group_id, category_id=category_id, status=user.status,
                tag_ids=self.POST.decode_tag_ids(ip=ip, tag_ids=user.tag_ids),
                publish_at=user.publish_at,
                expires_at=user.expires_at, comments_enabled=user.comments_enabled,
                links=self.POST.decode_links(ip=ip, links=[(link.type, link.id) for link in user.links]),
            )
            return {"post_id": post_id, "is_global": False}

        @app.post('/post/delete', dependencies=[Depends(rate_limit(50, 5))])
        @RequiredGroupPermissions('group.post.delete')
        def deletegrouppost(user: DeletePost, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            deleted = self.POST.delete_post(
                ip=ip, user_id=user_id,
                post_ids=[self.POST.decode_post_id(ip=ip, post_id_encrypted=post_id) for post_id in user.post_id],
                scope="group",
            )
            return {"deleted": deleted, "scope": "group"}

        @app.post('/post/modify', dependencies=[Depends(rate_limit(50, 5))])
        @RequiredGroupPermissions('group.post.modify')
        def modifygrouppost(user: ModifyPost, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            if not user.group_id or not user.group_id.strip():
                raise MissingPrerequisites(ip=ip, message="A csoportos bejegyzés módosításához a group_id kötelező.", extra={})
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            post_id = self.POST.decode_post_id(ip=ip, post_id_encrypted=user.post_id)
            request_group_id = GroupID().decode(user.group_id)
            category_id = PostCategoryIDCover().decode(user.category_id) if user.category_id and user.category_id.strip() else None
            author_id = UserID().decode(user.author_id) if user.author_id and user.author_id.strip() else None
            changes = self.POST.modify_post(
                ip=ip, user_id=user_id, post_id=post_id, scope="group",
                requester_group_id=request_group_id, title=user.title, content=user.content,
                is_global=user.is_global, group_id=None, category_id=category_id, author_id=author_id,
                status=user.status,
                tag_ids=None if user.tag_ids is None else self.POST.decode_tag_ids(ip=ip, tag_ids=user.tag_ids),
                publish_at=user.publish_at,
                expires_at=user.expires_at, clear_expires_at=user.clear_expires_at,
                comments_enabled=user.comments_enabled,
                links=None if user.links is None else self.POST.decode_links(
                    ip=ip, links=[(link.type, link.id) for link in user.links]),
            )
            return {"post_id": user.post_id, "changes": changes, "scope": "group"}

    def _register_post_read_tracking_routes(self):
        @app.post('/post/read', dependencies=[Depends(rate_limit(120, 2))])
        @RequiredGroupPermissions('group.post.read')
        def readgrouppost(user: ReadPost, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            if not user.group_id or not user.group_id.strip():
                raise MissingPrerequisites(ip=ip, message="Az olvasottság jelöléséhez a group_id kötelező.", extra={})
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            marked = self.POST.mark_read(
                ip=ip, user_id=user_id,
                post_ids=[self.POST.decode_post_id(ip=ip, post_id_encrypted=p) for p in user.post_id],
                requester_group_id=GroupID().decode(user.group_id))
            return {"marked": marked, "scope": "group"}

        @app.post('/post/unread-count', dependencies=[Depends(rate_limit(120, 2))])
        @RequiredGroupPermissions('group.post.read')
        def unreadgrouppostcount(user: GetUnreadCount, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            if not user.group_id or not user.group_id.strip():
                raise MissingPrerequisites(ip=ip, message="Az olvasatlan számláláshoz a group_id kötelező.", extra={})
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return {
                "unread": self.POST.get_unread_count(
                    ip=ip, user_id=user_id, scope="group", requester_group_id=GroupID().decode(user.group_id)),
                "scope": "group"}

        @app.post('/post/readers', dependencies=[Depends(rate_limit(60, 2))])
        @RequiredGroupPermissions('group.post.read')
        def getgrouppostreaders(user: GetPostReaders, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            if not user.group_id or not user.group_id.strip():
                raise MissingPrerequisites(ip=ip, message="Az olvasók lekérdezéséhez a group_id kötelező.", extra={})
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return self.POST.get_readers(
                ip=ip, user_id=user_id, post_id=self.POST.decode_post_id(ip=ip, post_id_encrypted=user.post_id),
                page_number=user.page_number, limit=user.limit, scope="group",
                requester_group_id=GroupID().decode(user.group_id))

    def _register_post_comment_routes(self):
        @app.post('/post/comment/create', dependencies=[Depends(rate_limit(50, 5))])
        @RequiredGroupPermissions('group.post.comment.create')
        def creategrouppostcomment(user: CreatePostComment, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            group_id = self._required_group_id(ip, user.group_id)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return {"comment_id": self.COMMENT.create_comment(
                ip=ip, user_id=user_id, post_id=self.POST.decode_post_id(ip=ip, post_id_encrypted=user.post_id),
                content=user.content, parent_id=user.parent_id, scope="group", requester_group_id=group_id)}

        @app.post('/post/comment/modify', dependencies=[Depends(rate_limit(50, 5))])
        @RequiredGroupPermissions('group.post.comment.create')
        def modifygrouppostcomment(user: ModifyPostComment, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            group_id = self._required_group_id(ip, user.group_id)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return {"modified": self.COMMENT.modify_comment(
                ip=ip, user_id=user_id, comment_id=self.COMMENT.decode_comment_id(ip, user.comment_id),
                content=user.content, scope="group", requester_group_id=group_id)}

        @app.post('/post/comment/delete', dependencies=[Depends(rate_limit(50, 5))])
        @RequiredGroupPermissions('group.post.read')
        def deletegrouppostcomment(user: DeletePostComment, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            group_id = self._required_group_id(ip, user.group_id)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return {"deleted": self.COMMENT.delete_comment(
                ip=ip, user_id=user_id, comment_id=self.COMMENT.decode_comment_id(ip, user.comment_id),
                scope="group", requester_group_id=group_id)}

        @app.post('/post/comment/get', dependencies=[Depends(rate_limit(120, 2))])
        @RequiredGroupPermissions('group.post.read')
        def getgrouppostcomments(user: GetPostComments, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            group_id = self._required_group_id(ip, user.group_id)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return self.COMMENT.get_comments(
                ip=ip, user_id=user_id, post_id=self.POST.decode_post_id(ip=ip, post_id_encrypted=user.post_id),
                page_number=user.page_number, limit=user.limit, scope="group", requester_group_id=group_id)

    def _register_post_reaction_routes(self):
        @app.post('/post/reaction/set', dependencies=[Depends(rate_limit(120, 2))])
        @RequiredGroupPermissions('group.post.comment.create')
        def setgrouppostreaction(user: SetPostReaction, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            group_id = self._required_group_id(ip, user.group_id)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return {"added": self.COMMENT.set_reaction(
                ip=ip, user_id=user_id, post_id=self.POST.decode_post_id(ip=ip, post_id_encrypted=user.post_id),
                comment_id=user.comment_id, emoji=user.emoji, remove=False,
                scope="group", requester_group_id=group_id)}

        @app.post('/post/reaction/remove', dependencies=[Depends(rate_limit(120, 2))])
        @RequiredGroupPermissions('group.post.comment.create')
        def removegrouppostreaction(user: SetPostReaction, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            group_id = self._required_group_id(ip, user.group_id)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return {"removed": self.COMMENT.set_reaction(
                ip=ip, user_id=user_id, post_id=self.POST.decode_post_id(ip=ip, post_id_encrypted=user.post_id),
                comment_id=user.comment_id, emoji=user.emoji, remove=True,
                scope="group", requester_group_id=group_id)}

        @app.post('/post/reaction/get', dependencies=[Depends(rate_limit(120, 2))])
        @RequiredGroupPermissions('group.post.read')
        def getgrouppostreactions(user: GetPostReactions, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            group_id = self._required_group_id(ip, user.group_id)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return self.COMMENT.get_post_reactions(
                ip=ip, user_id=user_id, post_id=self.POST.decode_post_id(ip=ip, post_id_encrypted=user.post_id),
                scope="group", requester_group_id=group_id)

    @staticmethod
    def _required_group_id(ip: str, raw_group_id: str | None):
        if not raw_group_id or not raw_group_id.strip():
            raise MissingPrerequisites(ip=ip, message="A csoportos művelethez a group_id kötelező.", extra={})
        return GroupID().decode(raw_group_id)

    def _register_post_revision_routes(self):
        @app.post('/post/revision/list', dependencies=[Depends(rate_limit(60, 2))])
        @RequiredGroupPermissions('group.post.read')
        def listgrouppostrevisions(user: GetPostRevisions, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            group_id = self._required_group_id(ip, user.group_id)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return self.REVISION.list_revisions(
                ip=ip, user_id=user_id, post_id=self.POST.decode_post_id(ip=ip, post_id_encrypted=user.post_id),
                page_number=user.page_number, limit=user.limit, scope="group", requester_group_id=group_id)

        @app.post('/post/revision/get', dependencies=[Depends(rate_limit(60, 2))])
        @RequiredGroupPermissions('group.post.read')
        def getgrouppostrevision(user: GetPostRevision, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            group_id = self._required_group_id(ip, user.group_id)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return self.REVISION.get_revision(
                ip=ip, user_id=user_id, post_id=self.POST.decode_post_id(ip=ip, post_id_encrypted=user.post_id),
                version=user.version, scope="group", requester_group_id=group_id)

        @app.post('/post/revision/restore', dependencies=[Depends(rate_limit(50, 5))])
        @RequiredGroupPermissions('group.post.modify')
        def restoregrouppostrevision(user: RestorePostRevision, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            group_id = self._required_group_id(ip, user.group_id)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            changes = self.REVISION.restore_revision(
                ip=ip, user_id=user_id, post_id=self.POST.decode_post_id(ip=ip, post_id_encrypted=user.post_id),
                version=user.version, scope="group", requester_group_id=group_id)
            return {"post_id": user.post_id, "changes": changes, "scope": "group"}

    def _register_post_review_author_routes(self):
        @app.post('/post/review/submit', dependencies=[Depends(rate_limit(50, 5))])
        @RequiredGroupPermissions('group.post.modify')
        def submitgrouppostreview(user: ReviewPost, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            group_id = self._required_group_id(ip, user.group_id)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return {"post_id": user.post_id, "status": self.REVIEW.submit(
                ip=ip, user_id=user_id, post_id=self.POST.decode_post_id(ip=ip, post_id_encrypted=user.post_id),
                scope="group", requester_group_id=group_id)}

        @app.post('/post/review/withdraw', dependencies=[Depends(rate_limit(50, 5))])
        @RequiredGroupPermissions('group.post.modify')
        def withdrawgrouppostreview(user: ReviewPost, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            group_id = self._required_group_id(ip, user.group_id)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return {"post_id": user.post_id, "status": self.REVIEW.withdraw(
                ip=ip, user_id=user_id, post_id=self.POST.decode_post_id(ip=ip, post_id_encrypted=user.post_id),
                scope="group", requester_group_id=group_id)}

        @app.post('/post/review/settings/get', dependencies=[Depends(rate_limit(60, 2))])
        @RequiredGroupPermissions('group.post.read')
        def getgrouppostreviewsetting(user: GetPostReviewSetting, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return self.REVIEW.get_setting(ip=ip, group_id=self._required_group_id(ip, user.group_id))

    def _register_post_review_reviewer_routes(self):
        @app.post('/post/review/approve', dependencies=[Depends(rate_limit(50, 5))])
        @RequiredGroupPermissions('group.post.review')
        def approvegrouppost(user: ReviewPost, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            group_id = self._required_group_id(ip, user.group_id)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return {"post_id": user.post_id, "status": self.REVIEW.decide(
                ip=ip, user_id=user_id, post_id=self.POST.decode_post_id(ip=ip, post_id_encrypted=user.post_id),
                approve=True, comment=None, scope="group", requester_group_id=group_id)}

        @app.post('/post/review/reject', dependencies=[Depends(rate_limit(50, 5))])
        @RequiredGroupPermissions('group.post.review')
        def rejectgrouppost(user: RejectPost, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            group_id = self._required_group_id(ip, user.group_id)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return {"post_id": user.post_id, "status": self.REVIEW.decide(
                ip=ip, user_id=user_id, post_id=self.POST.decode_post_id(ip=ip, post_id_encrypted=user.post_id),
                approve=False, comment=user.comment, scope="group", requester_group_id=group_id)}

        @app.post('/post/review/pending', dependencies=[Depends(rate_limit(60, 2))])
        @RequiredGroupPermissions('group.post.review')
        def getgrouppendingreviews(user: GetPendingReviews, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            group_id = self._required_group_id(ip, user.group_id)
            return self.REVIEW.list_pending(
                ip=ip, page_number=user.page_number, limit=user.limit, scope="group", requester_group_id=group_id)

        @app.post('/post/review/settings/set', dependencies=[Depends(rate_limit(20, 5))])
        @RequiredGroupPermissions('group.post.review.manage')
        def setgrouppostreviewsetting(user: SetPostReviewSetting, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return self.REVIEW.set_setting(
                ip=ip, group_id=self._required_group_id(ip, user.group_id), required=user.required)

    def _register_post_tag_routes(self):
        @app.post('/post/tag/create', dependencies=[Depends(rate_limit(50, 5))])
        @RequiredGroupPermissions('group.post.tag.manage')
        def creategroupposttag(user: CreatePostTag, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            if not user.group_id or not user.group_id.strip():
                raise MissingPrerequisites(ip=ip, message="A csoportos címke létrehozásához a group_id kötelező.", extra={})
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return {"tag_id": self.POST.create_post_tag(
                ip=ip, name=user.name, group_id=GroupID().decode(user.group_id), created_by=user_id)}

        @app.post('/post/tag/delete', dependencies=[Depends(rate_limit(50, 5))])
        @RequiredGroupPermissions('group.post.tag.manage')
        def deletegroupposttag(user: DeletePostTag, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            if not user.group_id or not user.group_id.strip():
                raise MissingPrerequisites(ip=ip, message="A csoportos címke törléséhez a group_id kötelező.", extra={})
            return {"deleted": self.POST.delete_post_tag(
                ip=ip, tag_id=user.tag_id, group_id=GroupID().decode(user.group_id))}

        @app.post('/post/tag/get', dependencies=[Depends(rate_limit(120, 2))])
        @RequiredGroupPermissions('group.post.read')
        def getgroupposttags(user: GetPostTag, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            if not user.group_id or not user.group_id.strip():
                raise MissingPrerequisites(ip=ip, message="A csoportos címkék lekérdezéséhez a group_id kötelező.", extra={})
            return {"tags": self.POST.get_post_tags(ip=ip, group_id=GroupID().decode(user.group_id))}

    def _register_post_pin_routes(self):
        @app.post('/post/pin', dependencies=[Depends(rate_limit(50, 5))])
        @RequiredGroupPermissions('group.post.pin')
        def pingrouppost(user: PinPost, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            if not user.group_id or not user.group_id.strip():
                raise MissingPrerequisites(ip=ip, message="A csoportos bejegyzés kitűzéséhez a group_id kötelező.", extra={})
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            post_id = self.POST.decode_post_id(ip=ip, post_id_encrypted=user.post_id)
            request_group_id = GroupID().decode(user.group_id)
            pinned = self.POST.pin_post(
                ip=ip, user_id=user_id, post_id=post_id, pinned=user.pinned,
                scope="group", requester_group_id=request_group_id,
            )
            return {"post_id": user.post_id, "is_pinned": pinned, "scope": "group"}

    def _register_post_trash_routes(self):
        @app.post('/post/restore', dependencies=[Depends(rate_limit(50, 5))])
        @RequiredGroupPermissions('group.post.restore')
        def restoregrouppost(user: RestorePost, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            restored = self.POST.restore_post(
                ip=ip, user_id=user_id,
                post_ids=[self.POST.decode_post_id(ip=ip, post_id_encrypted=post_id) for post_id in user.post_id],
                scope="group",
            )
            return {"restored": restored, "scope": "group"}

        @app.post('/post/purge', dependencies=[Depends(rate_limit(50, 5))])
        @RequiredGroupPermissions('group.post.purge')
        def purgegrouppost(user: PurgePost, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            purged = self.POST.purge_post(
                ip=ip, user_id=user_id,
                post_ids=[self.POST.decode_post_id(ip=ip, post_id_encrypted=post_id) for post_id in user.post_id],
                scope="group",
            )
            return {"purged": purged, "scope": "group"}

        @app.post('/post/trash', dependencies=[Depends(rate_limit(120, 2))])
        @RequiredGroupPermissions('group.post.read')
        def getgroupposttrash(user: GetPostPanel, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            if not user.group_id or not user.group_id.strip():
                raise MissingPrerequisites(ip=ip, message="A csoportos kuka lekérdezéséhez a group_id kötelező.", extra={})
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return self.POST.get_trash(
                ip=ip, user_id=user_id, page_number=user.page_number,
                load_post_number=user.load_post_number, scope="group",
                requester_group_id=GroupID().decode(user.group_id))

    def _register_post_read_routes(self):
        @app.post('/post/get', dependencies=[Depends(rate_limit(120, 2))])
        @RequiredGroupPermissions('group.post.read')
        def getgrouppost(user: GetPost, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            if not user.group_id or not user.group_id.strip():
                raise MissingPrerequisites(ip=ip, message="A csoportos bejegyzés lekérdezéséhez a group_id kötelező.", extra={})
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            post_id = self.POST.decode_post_id(ip=ip, post_id_encrypted=user.post_id)
            request_group_id = GroupID().decode(user.group_id)
            post = self.POST.get_post(ip=ip, user_id=user_id, post_id=post_id, requester_group_id=request_group_id)
            if not isinstance(post, dict) or post.get("post", {}).get("is_global") is not False:
                raise ValidationError(ip=ip, message="A kért bejegyzés nem csoportos.", extra={})
            return post

        @app.post('/post/panel', dependencies=[Depends(rate_limit(120, 2))])
        @RequiredGroupPermissions('group.post.read')
        def getgrouppostpanel(user: GetPostPanel, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            if not user.group_id or not user.group_id.strip():
                raise MissingPrerequisites(ip=ip, message="A csoportos bejegyzés panel lekérdezéséhez a group_id kötelező.", extra={})
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            request_group_id = GroupID().decode(user.group_id)
            return self.POST.GetPostPanel(
                ip=ip, user_id=user_id, page_number=user.page_number,
                load_post_number=user.load_post_number, scope="group", requester_group_id=request_group_id,
                status=user.status,
                tag_id=(self.POST.decode_tag_ids(ip=ip, tag_ids=[user.tag_id])[0]
                        if user.tag_id and user.tag_id.strip() else None),
            )

    def _register_post_category_routes(self):
        @app.post('/post/category/create', dependencies=[Depends(rate_limit(50, 5))])
        @RequiredGroupPermissions('group.post.category.create')
        # pyright: ignore[reportUnusedFunction]
        def creategrouppostcategory(user: CreatePostCategory, request: Request):  # pyright: ignore[reportUnusedFunction]  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            created_by = None
            if user.created_by and user.created_by.strip():
                created_by = UserID().decode(user.created_by)
            post_category_id = self.POST.create_post_category(
                ip=ip,
                name=user.name,
                description=user.description,
                created_by=created_by,
            )
            return {"post_category_id": post_category_id}

        @app.post('/post/category/modify', dependencies=[Depends(rate_limit(50, 5))])
        @RequiredGroupPermissions('group.post.category.modify')
        # pyright: ignore[reportUnusedFunction]
        def modifygrouppostcategory(user: ModifyPostCategory, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)

            created_by = None
            if user.created_by and user.created_by.strip():
                created_by = UserID().decode(user.created_by)

            changes = self.POST.modify_post_category(
                ip=ip,
                post_category_id=user.post_category_id,
                name=user.name,
                description=user.description,
                created_by=created_by,
            )
            return {"post_category_id": user.post_category_id, "changes": changes}

        @app.post('/post/category/delete', dependencies=[Depends(rate_limit(50, 5))])
        @RequiredGroupPermissions('group.post.category.delete')
        # pyright: ignore[reportUnusedFunction]
        def deletegrouppostcategory(user: DeletePostCategory, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            return {"deleted": self.POST.delete_post_category(
                ip=ip, post_category_id=user.post_category_id)}

        @app.post('/post/category/get', dependencies=[Depends(rate_limit(120, 2))])
        @RequiredGroupPermissions('group.post.category.read')
        # pyright: ignore[reportUnusedFunction]
        def getgrouppostcategory(user: GetPostCategory, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)

            created_by = None
            if user.created_by and user.created_by.strip():
                created_by = UserID().decode(user.created_by)

            return {
                "post_categories": self.POST.get_post_category(
                    ip=ip,
                    post_category_id=user.post_category_id,
                    name=user.name,
                    description=user.description,
                    created_by=created_by,
                    limit=user.limit,
                )
            }


Group_Api()
