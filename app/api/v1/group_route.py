from core import AuthenticationError, MissingPrerequisites, ValidationError,logger
from fastapi import APIRouter,Depends,Request
from fastapi_limiter.depends import RateLimiter
from schemas.IN import (
    CreateGroup,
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
    ModifyGroupCalendarEvent,
    DeleteGroupCalendarEvent,
    CreatePost,
    CreatePostCategory,
    DeletePost,
    DeletePostCategory,
    GetPost,
    GetPostCategory,
    GetPostPanel,
    ModifyPost,
    ModifyPostCategory,
)
from schemas.OUT import GroupCreate
app = APIRouter(prefix="/v1/group",tags=["Group"])
from services.auth.token.access import AccessTokenUserID
from services.group import Group
from services.permissions import RequiredPermissions, RequiredGroupPermissions
from services.post.post import PostServices
from services.post.utils.get.category.cover import PostCategoryIDCover
from services.user.utils.get.user_id_corver import UserID
from services.group.utils.get.group_id import GroupID
class Group_Api():
    def __init__(self) -> None:
        self.GROUP = Group()
        self.POST = PostServices()
        self._registerRouter()
    def _registerRouter(self):
        @app.get('/rb')


        @app.post('/create',response_model=GroupCreate,dependencies=[Depends(RateLimiter(times=20,minutes=5))])
        @RequiredPermissions('group.create')
        def creategroup(user:CreateGroup,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.creategroup(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")
        
        @app.post('/getusergroups',dependencies=[Depends(RateLimiter(times=50,minutes=1))])
        @RequiredPermissions('group.get.user')
        def getusergroup(user:GetUserGroup,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return {"objs:":self.GROUP.getusergroups(ip=ip,group=user)}
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/getgroups',dependencies=[Depends(RateLimiter(times=70,minutes=1))])
        @RequiredPermissions('group.get.all.group')
        def getallgroup(user:GetGroups,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return {"groups":self.GROUP.getallgroup(ip=ip)}
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/getusers',dependencies=[Depends(RateLimiter(times=120,minutes=2))])
        @RequiredGroupPermissions('group.role.get')
        def getgroupusers(user:GetGroupUsers,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return {"users": self.GROUP.getgroupusers(ip=ip,group=user)}
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/admin/getusers',dependencies=[Depends(RateLimiter(times=120,minutes=2))])
        @RequiredPermissions('group.get.users.admin.panel')
        def getgroupusersadminpanel(user:GetGroupUsers,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return {"users": self.GROUP.getgroupusers(ip=ip,group=user)}
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/admin/getusers/notingroup',dependencies=[Depends(RateLimiter(times=120,minutes=2))])
        @RequiredPermissions('group.get.users.notingroup.admin.panel')
        def getgroupmissingusersadminpanel(user:GetGroupMissingUsersAdmin,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.getgroupmissingusersadmin(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/delete',dependencies=[Depends(RateLimiter(times=20,minutes=4))])
        @RequiredPermissions('group.delete.group')
        def deletegroup(user:DeleteGroup,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.deletegroup(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")
        """
        TODO MEGKÉNNE TERVEZNI MENNI FOG
        @app.post('/getgroup',dependencies=[Depends(RateLimiter(times=20,minutes=4))])
        @RequiredPermissions('group.get.group')
        def getgroup(user:GetGroup,request: Request):
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                pass
            else:
                raise AuthenticationError(ip=False,message="IP not found")
        """

        @app.post('/modifygroupbase',dependencies=[Depends(RateLimiter(times=20,minutes=4))])
        @RequiredPermissions('group.modify.base')
        def modifygroupbase(user:ModifyGroupBase,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.modifygroupbase(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/create/add/usertogroup',dependencies=[Depends(RateLimiter(times=20,minutes=4))])
        @RequiredPermissions('group.create.add.usertogroup')
        def createuseraddtogroup(user:CreateAddUserToGroup,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.createaddusertogroup(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/delete/remove/userfromgroup',dependencies=[Depends(RateLimiter(times=20,minutes=4))])
        @RequiredPermissions('group.delete.remove.userfromgroup')
        def deleteremoveuserfromgroup(user:DeleteRemoveUserFromGroup,request: Request): # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.deleteremoveuserfromgroup(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/role/create',dependencies=[Depends(RateLimiter(times=30,minutes=5))])
        @RequiredGroupPermissions('group.role.create')
        def creategrouprole(user:CreateGroupRole,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.creategrouprole(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/role/get',dependencies=[Depends(RateLimiter(times=80,minutes=2))])
        @RequiredGroupPermissions('group.role.get')
        def getgrouprole(user:GetGroupRole,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return {"group_roles": self.GROUP.getgrouprole(ip=ip,group=user)}
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/role/modify',dependencies=[Depends(RateLimiter(times=30,minutes=5))])
        @RequiredGroupPermissions('group.role.modify')
        def modifygrouprole(user:ModifyGroupRole,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.modifygrouprole(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/role/delete',dependencies=[Depends(RateLimiter(times=20,minutes=5))])
        @RequiredGroupPermissions('group.role.delete')
        def deletegrouprole(user:DeleteGroupRole,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.deletegrouprole(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/permission/get/all',dependencies=[Depends(RateLimiter(times=90,minutes=2))])
        @RequiredGroupPermissions('group.permission.get.all')
        def getallgrouppermission(user:GetAllGroupPermission,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return {"group_permissions": self.GROUP.getallgrouppermission(ip=ip)}
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        
        @app.post('/admin/role/create',dependencies=[Depends(RateLimiter(times=30,minutes=5))])
        @RequiredPermissions('group.admin.role.management')
        def creategrouproleadmin(user:CreateGroupRole,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.creategrouprole(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")


        @app.post('/admin/role/get',dependencies=[Depends(RateLimiter(times=80,minutes=2))])
        @RequiredPermissions('group.admin.role.management')
        def getgrouproleadmin(user:GetGroupRole,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return {"group_roles": self.GROUP.getgrouprole(ip=ip,group=user)}
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/admin/role/modify',dependencies=[Depends(RateLimiter(times=30,minutes=5))])
        @RequiredPermissions('group.admin.role.management')
        def modifygrouproleadmin(user:ModifyGroupRole,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.modifygrouprole(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/admin/role/delete',dependencies=[Depends(RateLimiter(times=20,minutes=5))])
        @RequiredPermissions('group.admin.role.management')
        def deletegrouproleadmin(user:DeleteGroupRole,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.deletegrouprole(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/admin/permission/get/all',dependencies=[Depends(RateLimiter(times=90,minutes=2))])
        @RequiredPermissions('group.admin.role.management')
        def getallgrouppermissionadmin(user:GetAllGroupPermissionAdmin,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return {"group_permissions": self.GROUP.getallgrouppermission(ip=ip)}
            else:
                raise AuthenticationError(ip=False,message="IP not found")      

        @app.post('/admin/member/role/add',dependencies=[Depends(RateLimiter(times=40,minutes=5))])
        @RequiredPermissions('group.admin.role.management')
        def addmemberroleadmin(user:AddGroupMemberRole,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.addgroupmemberrole(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/admin/member/role/modify',dependencies=[Depends(RateLimiter(times=40,minutes=5))])
        @RequiredPermissions('group.admin.role.management')
        def modifymemberroleadmin(user:ModifyGroupMemberRole,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.modifygroupmemberrole(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/admin/member/role/remove',dependencies=[Depends(RateLimiter(times=40,minutes=5))])
        @RequiredPermissions('group.admin.role.management')
        def removememberroleadmin(user:RemoveGroupMemberRole,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.removegroupmemberrole(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/admin/role/permission/set/fixed',dependencies=[Depends(RateLimiter(times=25,minutes=5))])
        @RequiredPermissions('group.admin.role.management')
        def setfixedpermissionforgrouproleadmin(user:SetGroupRoleFixedPermission,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.setfixedpermissionforgrouprole(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")  

        @app.get('/permission')
        def getusergrouppermission(user:GetUserGroupPermission,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.getusergrouppermission(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/role/permission/set/fixed',dependencies=[Depends(RateLimiter(times=25,minutes=5))])
        @RequiredGroupPermissions('group.role.permission.set.fixed')
        def setfixedpermissionforgrouprole(user:SetGroupRoleFixedPermission,request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.setfixedpermissionforgrouprole(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/calendar/create',dependencies=[Depends(RateLimiter(times=35,minutes=5))])
        @RequiredGroupPermissions('group.calendar.write')
        def creategroupcalendar(user:CreateGroupCalendar,request: Request): # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.creategroupcalendar(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/calendar/get',dependencies=[Depends(RateLimiter(times=90,minutes=2))])
        @RequiredGroupPermissions('group.calendar.read')
        def getgroupcalendar(user:GetGroupCalendar,request: Request): # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return {"group_calendars": self.GROUP.getgroupcalendar(ip=ip,group=user)}
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/calendar/modify',dependencies=[Depends(RateLimiter(times=35,minutes=5))])
        @RequiredGroupPermissions('group.calendar.write')
        def modifygroupcalendar(user:ModifyGroupCalendar,request: Request): # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.modifygroupcalendar(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/calendar/delete',dependencies=[Depends(RateLimiter(times=30,minutes=5))])
        @RequiredGroupPermissions('group.calendar.write')
        def deletegroupcalendar(user:DeleteGroupCalendar,request: Request): # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.deletegroupcalendar(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/calendar/event/create',dependencies=[Depends(RateLimiter(times=50,minutes=5))])
        @RequiredGroupPermissions('group.calendar.event.write')
        def creategroupcalendarevent(user:CreateGroupCalendarEvent,request: Request): # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.creategroupcalendarevent(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/calendar/event/get',dependencies=[Depends(RateLimiter(times=120,minutes=2))])
        @RequiredGroupPermissions('group.calendar.event.read')
        def getgroupcalendarevent(user:GetGroupCalendarEvent,request: Request): # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return {"group_calendar_events": self.GROUP.getgroupcalendarevent(ip=ip,group=user)}
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/calendar/event/modify',dependencies=[Depends(RateLimiter(times=45,minutes=5))])
        @RequiredGroupPermissions('group.calendar.event.write',)
        def modifygroupcalendarevent(user:ModifyGroupCalendarEvent,request: Request): # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.modifygroupcalendarevent(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/calendar/event/delete',dependencies=[Depends(RateLimiter(times=45,minutes=5))])
        @RequiredGroupPermissions('group.calendar.event.write')
        def deletegroupcalendarevent(user:DeleteGroupCalendarEvent,request: Request): # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip != None:
                return self.GROUP.deletegroupcalendarevent(ip=ip,group=user)
            else:
                raise AuthenticationError(ip=False,message="IP not found")

        @app.post('/post/create',dependencies=[Depends(RateLimiter(times=50,minutes=5))])
        @RequiredGroupPermissions('group.post.create')
        def creategrouppost(user:CreatePost,request: Request): # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip == None:
                raise AuthenticationError(ip=False,message="IP not found")
            if not isinstance(user.category_id, str) or not user.category_id.strip():
                raise MissingPrerequisites(
                    ip=ip,
                    message="A csoportos bejegyzés létrehozásához a category_id kötelező.",
                )
            if not isinstance(user.group_id, str) or not user.group_id.strip():
                raise MissingPrerequisites(
                    ip=ip,
                    message="A csoportos bejegyzés létrehozásához a group_id kötelező.",
                )
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            category_id = PostCategoryIDCover().decode(user.category_id)
            logger.debug(ip=False,e=f"POST_GROUP_ID:{user.group_id}")
            post_id = self.POST.create_post(
                ip=ip,
                user_id=user_id,
                title=user.title,
                content=user.content,
                is_global=False,
                group_id=user.group_id,
                category_id=category_id,
            )
            return {"post_id": post_id, "is_global": False}

        @app.post('/post/delete',dependencies=[Depends(RateLimiter(times=50,minutes=5))])
        @RequiredGroupPermissions('group.post.delete')
        def deletegrouppost(user:DeletePost,request: Request): # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip == None:
                raise AuthenticationError(ip=False,message="IP not found")
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            deleted = self.POST.delete_post(
                ip=ip,
                user_id=user_id,
                post_ids=[
                    self.POST.decode_post_id(ip=ip, post_id_encrypted=post_id)
                    for post_id in user.post_id
                ],
                scope="group",
            )
            return {
                "deleted": deleted,
                "scope": "group",
            }

        @app.post('/post/modify',dependencies=[Depends(RateLimiter(times=50,minutes=5))])
        @RequiredGroupPermissions('group.post.modify')
        def modifygrouppost(user:ModifyPost,request: Request): # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip == None:
                raise AuthenticationError(ip=False,message="IP not found")
            if not isinstance(user.group_id, str) or not user.group_id.strip():
                raise MissingPrerequisites(
                    ip=ip,
                    message="A csoportos bejegyzés módosításához a group_id kötelező.",
                )

            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            post_id = self.POST.decode_post_id(ip=ip, post_id_encrypted=user.post_id)
            request_group_id = GroupID().decode(user.group_id)

            category_id = None
            if isinstance(user.category_id, str) and user.category_id.strip():
                category_id = PostCategoryIDCover().decode(user.category_id)

            author_id = None
            if isinstance(user.author_id, str) and user.author_id.strip():
                author_id = UserID().decode(user.author_id)

            group_id = None
            if isinstance(user.group_id, str) and user.group_id.strip():
                group_id = GroupID().decode(user.group_id)

            changes = self.POST.modify_post(
                ip=ip,
                user_id=user_id,
                post_id=post_id,
                scope="group",
                requester_group_id=request_group_id,
                title=user.title,
                content=user.content,
                is_global=user.is_global,
                group_id=group_id,
                category_id=category_id,
                author_id=author_id,
            )
            return {"post_id": user.post_id, "changes": changes, "scope": "group"}

        @app.post('/post/get',dependencies=[Depends(RateLimiter(times=120,minutes=2))])
        @RequiredGroupPermissions('group.post.read')
        def getgrouppost(user:GetPost,request: Request): # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip == None:
                raise AuthenticationError(ip=False,message="IP not found")
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            post_id = self.POST.decode_post_id(ip=ip, post_id_encrypted=user.post_id)
            post = self.POST.get_post(ip=ip,user_id=user_id,post_id=post_id)
            if not isinstance(post, dict) or post.get("post", {}).get("is_global") is not False:
                raise ValidationError(ip=ip,message=f"A kért bejegyzés nem csoportos. (POST_ID:{post_id})")
            return post

        @app.post('/post/panel',dependencies=[Depends(RateLimiter(times=120,minutes=2))])
        @RequiredGroupPermissions('group.post.read')
        def getgrouppostpanel(user:GetPostPanel,request: Request): # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip == None:
                raise AuthenticationError(ip=False,message="IP not found")
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            return self.POST.GetPostPanel(
                ip=ip,
                user_id=user_id,
                page_number=user.page_number,
                load_post_number=user.load_post_number,
                scope="group",
            )

        @app.post('/post/category/create',dependencies=[Depends(RateLimiter(times=50,minutes=5))])
        @RequiredGroupPermissions('group.post.category.create')
        def creategrouppostcategory(user:CreatePostCategory,request: Request): # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip == None:
                raise AuthenticationError(ip=False,message="IP not found")
            created_by = None
            if isinstance(user.created_by, str) and user.created_by.strip():
                created_by = UserID().decode(user.created_by)
            post_category_id = self.POST.create_post_category(
                ip=ip,
                name=user.name,
                description=user.description,
                created_by=created_by,
            )
            return {"post_category_id": post_category_id}

        @app.post('/post/category/modify',dependencies=[Depends(RateLimiter(times=50,minutes=5))])
        @RequiredGroupPermissions('group.post.category.modify')
        def modifygrouppostcategory(user:ModifyPostCategory,request: Request): # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip == None:
                raise AuthenticationError(ip=False,message="IP not found")

            created_by = None
            if isinstance(user.created_by, str) and user.created_by.strip():
                created_by = UserID().decode(user.created_by)

            changes = self.POST.modify_post_category(
                ip=ip,
                post_category_id=user.post_category_id,
                name=user.name,
                description=user.description,
                created_by=created_by,
            )
            return {"post_category_id": user.post_category_id, "changes": changes}

        @app.post('/post/category/delete',dependencies=[Depends(RateLimiter(times=50,minutes=5))])
        @RequiredGroupPermissions('group.post.category.delete')
        def deletegrouppostcategory(user:DeletePostCategory,request: Request): # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip == None:
                raise AuthenticationError(ip=False,message="IP not found")
            return {"deleted": self.POST.delete_post_category(ip=ip, post_category_id=user.post_category_id)}

        @app.post('/post/category/get',dependencies=[Depends(RateLimiter(times=120,minutes=2))])
        @RequiredGroupPermissions('group.post.category.read')
        def getgrouppostcategory(user:GetPostCategory,request: Request): # pyright: ignore[reportUnusedFunction]
            ip = request.headers.get("x-forwarded-for")
            if ip == None:
                raise AuthenticationError(ip=False,message="IP not found")

            created_by = None
            if isinstance(user.created_by, str) and user.created_by.strip():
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
