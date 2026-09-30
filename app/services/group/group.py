from uuid import UUID
import asyncio
from sqlalchemy.exc import SQLAlchemyError
from core import AppError, BusinessRuleError, DatabaseError, MissingPrerequisites, PermissionDeniedError, RecordNotFoundError, logger
from db.session import SessionLocal
from models import (
    event_attendance_model,
    event_invitation_model,
    event_rsvp_model,
    group_calendar_event_model,
    group_calendar_model,
    group_permissions_model,
    group_members_models,
    group_role_permission_model,
    group_roles_model,
    groups_model,
    user_model,
)

from schemas.IN import CreateGroup as CrateGroup_Input
from schemas.IN import DeleteGroup as DeleteGroup_Input
from schemas.IN import GetUserGroup as GetUserGroup_Input
from schemas.IN import GetGroup as GetGroup_Input
from schemas.IN import GetGroupUsers as GetGroupUsers_Input
from schemas.IN import GetGroupMissingUsersAdmin as GetGroupMissingUsersAdmin_Input
from schemas.IN import ModifyGroupBase as ModifyGroupBase_Input
from schemas.IN import CreateAddUserToGroup as CreateAddUserToGroup_Input
from schemas.IN import DeleteRemoveUserFromGroup as DeleteRemoveUserFromGroup_Input
from schemas.IN import AddGroupMemberRole as AddGroupMemberRole_Input
from schemas.IN import ModifyGroupMemberRole as ModifyGroupMemberRole_Input
from schemas.IN import RemoveGroupMemberRole as RemoveGroupMemberRole_Input
from schemas.IN import CreateGroupRole as CreateGroupRole_Input
from schemas.IN import GetGroupRole as GetGroupRole_Input
from schemas.IN import ModifyGroupRole as ModifyGroupRole_Input
from schemas.IN import DeleteGroupRole as DeleteGroupRole_Input
from schemas.IN import SetGroupRoleFixedPermission as SetGroupRoleFixedPermission_Input
from schemas.IN import CreateGroupCalendar as CreateGroupCalendar_Input
from schemas.IN import GetGroupCalendar as GetGroupCalendar_Input
from schemas.IN import ModifyGroupCalendar as ModifyGroupCalendar_Input
from schemas.IN import DeleteGroupCalendar as DeleteGroupCalendar_Input
from schemas.IN import CreateGroupCalendarEvent as CreateGroupCalendarEvent_Input
from schemas.IN import GetGroupCalendarEvent as GetGroupCalendarEvent_Input
from schemas.IN import ModifyGroupCalendarEvent as ModifyGroupCalendarEvent_Input
from schemas.IN import DeleteGroupCalendarEvent as DeleteGroupCalendarEvent_Input
from schemas.IN import DeleteGlobalGroupCalendarEvent as DeleteGlobalGroupCalendarEvent_Input
from schemas.IN import SetEventRsvp as SetEventRsvp_Input
from schemas.IN import GetEventRsvp as GetEventRsvp_Input
from schemas.IN import MarkEventAttendance as MarkEventAttendance_Input
from schemas.IN import GetEventAttendance as GetEventAttendance_Input
from schemas.IN import CreateEventInvitation as CreateEventInvitation_Input
from schemas.IN import RespondEventInvitation as RespondEventInvitation_Input
from schemas.IN import GetEventInvitation as GetEventInvitation_Input
from schemas.IN import GetEventParticipants as GetEventParticipants_Input
from schemas.IN import GetUserGroupPermission as GetUserGroupPermission_Input
from schemas.JSON.group import GroupSchemas

from services.group.utils.create import (
    CreateEventInvitation,
    CreateGroup,
    CreateGroupCalendar,
    CreateGroupCalendarEvent,
    CreateGroupRole,
    MarkEventAttendance,
    SetEventRsvp,
)
from services.group.utils.create.calendar_event import AllowedOptions
from services.group.utils.get import GroupID
from services.group.utils.delete import (
    DeleteGroup,
    DeleteGroupCalendar,
    DeleteGroupCalendarEvent,
    DeleteGroupMember,
    DeleteGroupRole,
)
from utils.getuserid import GetUserId

from services.group.utils.get.member.group_member_all_group_from_user_id import GetGroupMemberAllGroupFromUserID
from services.group.utils.get.member.group_member_id_from_group_id_and_user_id import GetGroupMemberIDFromGroupIDAndUserID
from services.group.utils.get.member.group_member_len_from_group_id import GetGroupMemberLenFromGroupID
from services.group.utils.get.group_name import GetGroupName
from services.group.utils.get.calendar.event.serialize import serialize_group_calendar_event
from services.group.utils.get.calendar.event.response_window import EventResponseClosedReason
from services.group.utils.get.group_description import GetGroupDescription
from services.group.utils.get.all_group import GetAllGroup
from services.group.utils.modify.group import ModifyGroup
from services.group.utils.modify import (
    ModifyGroupCalendar,
    ModifyGroupCalendarEvent,
    ModifyRole,
    RespondEventInvitation,
)
from services.group.utils.create.member import CreateGroupMember
from services.user.utils.get.user_id_corver import UserID
from services.user.utils.get.user_fullname import GetUserFullName
from services.notifiers import Notifiers

from conf.notifiers.structures import CreateAddUserToGroup as CreateAddUserToGroup_Notifiers
from conf.notifiers.structures.group.user_removed_from_group import UserRemovedFromGroup
from conf.notifiers.structures.group.newgroupeventincalendar import NewGroupEventInCalendar
from conf.notifiers.structures.event import EventDateModified, EventDeleted, EventInvitationReceived, EventModified
from services.group.utils.get.member.group_member_all_from_group_id import GetGroupMemberAllFromGroupID
from services.group.utils.get.calendar.group_calendar_name_from_group_calendar_id import GetGroupCalendarNameFromGroupCalendarID
from conf.default.group_link import DefaultGroupLinkPermission
from conf.default.group_role import DefaultGroupRole
from services.auth.token.access import AccessTokenUserID
from sqlalchemy import and_

class Group():
    """
    Csoport-kezelő service réteg a `group` domain fő műveleteihez.

    Az osztály egységes belépési pontot ad csoportok létrehozásához,
    lekérdezéséhez, módosításához, törléséhez és tag hozzáadásához.
    A metódusok a szükséges utility osztályokat hívják, és API-barát
    válaszstruktúrát adnak vissza.

    Meghívás példa:
    ```python
    group_service = Group()
    result = group_service.getallgroup(ip="203.0.113.10")
    print(result)
    ```

    Visszatérési érték:
    - Metódusonként eltérő (`dict`, `list[dict]`, vagy `None`).
    - A részletes visszatéréseket az egyes publikus metódusok docstringje tartalmazza.

    Lehetséges kivételek:
    - `AuthenticationError`, `ValidationError`, `RecordNotFoundError`,
      `GroupNotFound`, `DatabaseError`, `DatabaseRecordError`, `AppError`
      (a meghívott utility rétegből továbbdobva).
    """

    def __init__(self) -> None:
        logger.info(False, e="Group service Initing")

    def creategroup(self, ip: str, group: CrateGroup_Input):
        """
        Új csoport létrehozása a bemeneti séma alapján.

        Args:
            ip (str): A hívó IP címe hibakezeléshez és naplózáshoz.
            group (CreateGroup): A létrehozandó csoport adatai (`name`, `description`).

        Returns:
            dict[str, str] | None:
                - `{"message": "Csoport létrehozva."}` ha a létrehozás sikeres.
                - `None`, ha a utility nem ad vissza UUID-t.

        Raises:
            DatabaseError: Integritási vagy egyéb adatbázishiba esetén.

        Example:
            ```python
            service = Group()
            payload = CrateGroup_Input(name="Backend", description="Platform team")
            response = service.creategroup(ip="203.0.113.10", group=payload)
            ```
        """
        name = group.name
        description = group.description
        result = CreateGroup(ip=ip, name=name, description=description)
        if isinstance(result, UUID):
            defaults_initialized = True
            try:
                CreateGroupCalendar(
                    ip=ip,
                    group_id=result,
                    calendar_name="General",
                    calendar_description="Alapertelmezett csoportnaptar",
                )
                DefaultGroupRole(ip=ip).upgrade()
                DefaultGroupLinkPermission(ip=ip).upgrade()
            except Exception as exc:
                defaults_initialized = False
                logger.error(
                    ip=ip,
                    e=(
                        f"(GROUP_ID:{result}) A csoport letrejott, de az "
                        f"alapertelmezett role/calendar setup nem teljesult: {exc}"
                    ),
                )
            return {
                "message": "Csoport létrehozva.",
                "group_id": GroupID().encode(result),
                "defaults_initialized": defaults_initialized,
            }

    def getusergroups(self, ip: str, group: GetUserGroup_Input):
        """
        A tokenhez tartozó felhasználó összes csoportjának lekérdezése.

        Args:
            ip (str): A hívó IP címe.
            group (GetUserGroup): Bemeneti séma, amely tartalmazza a `Bearer` tokent.

        Returns:
            list[dict[str, str | int | None]] | None:
                - Csoportlista titkosított `id`, `name`, `description`, `member_number` mezőkkel.
                - `None`, ha a bearer üres/érvénytelen vagy nincs feldolgozható user.

        Raises:
            AuthenticationError: Hibás vagy nem használható token esetén.
            RecordNotFoundError: Ha a felhasználóhoz nem található csoporttagság.
            GroupNotFound: Ha egy tagsághoz tartozó csoport nem található.
            DatabaseError: Lekérdezési vagy egyéb adatbázishiba esetén.

        Example:
            ```python
            service = Group()
            payload = GetUserGroup_Input(Bearer="Bearer eyJ...")
            groups = service.getusergroups(ip="203.0.113.10", group=payload)
            ```
        """
        bearer = group.Bearer.strip()
        if bearer:
            user_id = GetUserId(ip=ip, access_token=bearer)()
            if user_id is not None:
                encrypted_groups: list[dict[str, str | int | None]] = []
                raw_group_ids = GetGroupMemberAllGroupFromUserID(
                    ip=ip,
                    user_id=user_id,
                    raise_if_empty=False,
                )
                for group_id in raw_group_ids:
                    id = GroupID().encode(group_id)
                    name = GetGroupName(ip=ip, group_id=group_id)
                    description = GetGroupDescription(ip=ip, group_id=group_id)
                    member_number = GetGroupMemberLenFromGroupID(ip=ip, group_id=group_id)
                    if name:
                        encrypted_groups.append(
                            GroupSchemas(
                                id=id,
                                name=name,
                                description=description,
                                member_number=member_number).to_dict())
                return encrypted_groups

    def getallgroup(self, ip: str):
        """
        Az összes csoport listázása API-barát szerkezetben.

        Args:
            ip (str): A hívó IP címe.

        Returns:
            list[dict[str, str | int | None]]: Az összes csoport adatai.

        Raises:
            RecordNotFoundError: Ha nincs elérhető csoport.
            DatabaseError: Váratlan adatbázishiba esetén.

        Example:
            ```python
            service = Group()
            groups = service.getallgroup(ip="203.0.113.10")
            ```
        """
        return GetAllGroup(ip)

    def getgroup(self, ip: str, group: GetGroup_Input):
        """
        Egy csoport alapadatainak lekérdezése titkosított `group_id` alapján.

        Visszatérési forma:
        - group_name
        - description
        """
        en_group_id = group.group_id
        group_id = GroupID().decode(en_group_id)
        self._ensure_group_exists(ip=ip, group_id=group_id)

        return {
            "group_name": GetGroupName(ip=ip, group_id=group_id),
            "description": GetGroupDescription(ip=ip, group_id=group_id),
        }

    def getgroupusers(self, ip: str, group: GetGroupUsers_Input):
        """
        Egy csoport felhasználóinak lekérdezése.

        Visszatérési forma:
        - name
        - email
        - group_role_id
        - group_role_name
        """
        en_group_id = group.group_id
        group_id = GroupID().decode(en_group_id)
        self._ensure_group_exists(ip=ip, group_id=group_id)

        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_group_users = (
                        Session.query(
                            user_model.User.id,
                            user_model.User.full_name,
                            user_model.User.username,
                            user_model.User.email,
                            group_roles_model.GroupRoles.id,
                            group_roles_model.GroupRoles.name,
                        )
                        .join(
                            group_members_models.GroupMembers,
                            group_members_models.GroupMembers.user_id == user_model.User.id,
                        )
                        .outerjoin(
                            group_roles_model.GroupRoles,
                            group_roles_model.GroupRoles.id
                            == group_members_models.GroupMembers.group_role_id,
                        )
                        .filter(group_members_models.GroupMembers.group_id == group_id)
                        .order_by(user_model.User.full_name.asc(), user_model.User.username.asc())
                        .all()
                    )

                    return [
                        {
                            "user_id": UserID().encode(user_id=user_id),
                            "name": full_name if isinstance(full_name, str) and full_name.strip() else username,
                            "email": email,
                            "group_role_id": str(group_role_id) if group_role_id is not None else None,
                            "group_role_name": group_role_name,
                        }
                        for user_id, full_name, username, email, group_role_id, group_role_name in db_group_users
                    ]
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(GROUP_ID:{group_id}) Varatlan adatbazishiba tortent "
                        f"a csoport felhasznaloinak lekerdezese soran: {exc}"
                    ),
                )

    def getgroupmissingusersadmin(self, ip: str, group: GetGroupMissingUsersAdmin_Input):
        """
        Admin panelhez azon felhasznalok listazasa, akik meg nem tagjai a csoportnak.

        Támogatott paraméterek:
        - page_number: hanyadik oldal
        - load_user_number: oldalméret
        """
        en_group_id = group.group_id
        group_id = GroupID().decode(en_group_id)
        page_number = group.page_number
        load_user_number = group.load_user_number

        self._ensure_group_exists(ip=ip, group_id=group_id)
        offset = (page_number - 1) * load_user_number

        with SessionLocal() as Session:
            try:
                with Session.begin():
                    member_subquery = (
                        Session.query(group_members_models.GroupMembers.user_id)
                        .filter(group_members_models.GroupMembers.group_id == group_id)
                    )

                    db_total = (
                        Session.query(user_model.User.id)
                        .filter(~user_model.User.id.in_(member_subquery))
                        .count()
                    )

                    db_users = (
                        Session.query(
                            user_model.User.id,
                            user_model.User.full_name,
                            user_model.User.username,
                            user_model.User.email,
                            user_model.User.is_active,
                        )
                        .filter(~user_model.User.id.in_(member_subquery))
                        .order_by(user_model.User.full_name.asc(), user_model.User.username.asc())
                        .offset(offset)
                        .limit(load_user_number)
                        .all()
                    )

                    users = [
                        {
                            "user_id": UserID().encode(user_id=user_id),
                            "name": full_name if isinstance(full_name, str) and full_name.strip() else username,
                            "email": email,
                            "is_active": is_active,
                        }
                        for user_id, full_name, username, email, is_active in db_users
                    ]

                    return {
                        "group_id": en_group_id,
                        "page_number": page_number,
                        "load_user_number": load_user_number,
                        "total": db_total,
                        "users": users,
                    }
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(GROUP_ID:{group_id}) Varatlan adatbazishiba tortent a csoporton kivuli "
                        f"felhasznalok lekerdezese soran: {exc}"
                    ),
                )

    def addgroupmemberrole(self, ip: str, group: AddGroupMemberRole_Input):
        en_group_id = group.group_id
        group_id = GroupID().decode(en_group_id)
        user_id = UserID().decode(group.user_id)
        group_role_id = self._to_uuid(
            ip=ip,
            raw_value=group.group_role_id,
            field_name="group_role_id")

        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_member = (
                        Session.query(group_members_models.GroupMembers)
                        .filter(
                            group_members_models.GroupMembers.group_id == group_id,
                            group_members_models.GroupMembers.user_id == user_id,
                        )
                        .first()
                    )
                    if db_member is None:
                        raise RecordNotFoundError(
                            ip=ip,
                            message=(
                                f"(GROUP_ID:{group_id} USER_ID:{user_id}) "
                                "A felhasznalo nem tagja a csoportnak."
                            ),
                        )
                    if db_member.group_role_id is not None:
                        raise AppError(
                            ip=ip,
                            message=(
                                f"(GROUP_ID:{group_id} USER_ID:{user_id}) "
                                "A felhasznalonak mar van csoportszerepe."
                            ),
                        )

                    db_role = (
                        Session.query(group_roles_model.GroupRoles.id)
                        .filter(
                            group_roles_model.GroupRoles.id == group_role_id,
                            group_roles_model.GroupRoles.group_id == group_id,
                        )
                        .first()
                    )
                    if db_role is None:
                        raise RecordNotFoundError(
                            ip=ip,
                            message=(
                                f"(GROUP_ID:{group_id} GROUP_ROLE_ID:{group_role_id}) "
                                "A csoportszerep nem talalhato ebben a csoportban."
                            ),
                        )

                    db_member.group_role_id = group_role_id
                    return {
                        "message": "Csoport szerepkor sikeresen hozzarendelve a felhasznalohoz.",
                        "group_id": en_group_id,
                        "user_id": group.user_id,
                        "group_role_id": str(group_role_id),
                    }
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(GROUP_ID:{group_id} USER_ID:{user_id} GROUP_ROLE_ID:{group_role_id}) "
                        f"Varatlan adatbazishiba a csoportszerepkor hozzarendelese soran: {exc}"
                    ),
                )

    def modifygroupmemberrole(self, ip: str, group: ModifyGroupMemberRole_Input):
        en_group_id = group.group_id
        group_id = GroupID().decode(en_group_id)
        user_id = UserID().decode(group.user_id)
        group_role_id = self._to_uuid(
            ip=ip,
            raw_value=group.group_role_id,
            field_name="group_role_id")

        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_member = (
                        Session.query(group_members_models.GroupMembers)
                        .filter(
                            group_members_models.GroupMembers.group_id == group_id,
                            group_members_models.GroupMembers.user_id == user_id,
                        )
                        .first()
                    )
                    if db_member is None:
                        raise RecordNotFoundError(
                            ip=ip,
                            message=(
                                f"(GROUP_ID:{group_id} USER_ID:{user_id}) "
                                "A felhasznalo nem tagja a csoportnak."
                            ),
                        )
                    if db_member.group_role_id is None:
                        raise AppError(
                            ip=ip,
                            message=(
                                f"(GROUP_ID:{group_id} USER_ID:{user_id}) "
                                "A felhasznalon nincs beallitott csoportszerepkor."
                            ),
                        )

                    db_role = (
                        Session.query(group_roles_model.GroupRoles.id)
                        .filter(
                            group_roles_model.GroupRoles.id == group_role_id,
                            group_roles_model.GroupRoles.group_id == group_id,
                        )
                        .first()
                    )
                    if db_role is None:
                        raise RecordNotFoundError(
                            ip=ip,
                            message=(
                                f"(GROUP_ID:{group_id} GROUP_ROLE_ID:{group_role_id}) "
                                "A csoportszerep nem talalhato ebben a csoportban."
                            ),
                        )

                    previous_group_role_id = db_member.group_role_id
                    db_member.group_role_id = group_role_id
                    return {
                        "message": "Csoport szerepkor sikeresen modositva a felhasznalon.",
                        "group_id": en_group_id,
                        "user_id": group.user_id,
                        "previous_group_role_id": str(previous_group_role_id),
                        "group_role_id": str(group_role_id),
                    }
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(GROUP_ID:{group_id} USER_ID:{user_id} GROUP_ROLE_ID:{group_role_id}) "
                        f"Varatlan adatbazishiba a csoportszerepkor modositas soran: {exc}"
                    ),
                )

    def removegroupmemberrole(self, ip: str, group: RemoveGroupMemberRole_Input):
        en_group_id = group.group_id
        group_id = GroupID().decode(en_group_id)
        user_id = UserID().decode(group.user_id)

        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_member = (
                        Session.query(group_members_models.GroupMembers)
                        .filter(
                            group_members_models.GroupMembers.group_id == group_id,
                            group_members_models.GroupMembers.user_id == user_id,
                        )
                        .first()
                    )
                    if db_member is None:
                        raise RecordNotFoundError(
                            ip=ip,
                            message=(
                                f"(GROUP_ID:{group_id} USER_ID:{user_id}) "
                                "A felhasznalo nem tagja a csoportnak."
                            ),
                        )
                    if db_member.group_role_id is None:
                        raise AppError(
                            ip=ip,
                            message=(
                                f"(GROUP_ID:{group_id} USER_ID:{user_id}) "
                                "A felhasznalon nincs eltavolithato csoportszerepkor."
                            ),
                        )

                    previous_group_role_id = db_member.group_role_id
                    db_member.group_role_id = None
                    return {
                        "message": "Csoport szerepkor sikeresen eltavolitva a felhasznalotol.",
                        "group_id": en_group_id,
                        "user_id": group.user_id,
                        "removed_group_role_id": str(previous_group_role_id),
                    }
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(GROUP_ID:{group_id} USER_ID:{user_id}) "
                        f"Varatlan adatbazishiba a csoportszerepkor eltavolitas soran: {exc}"
                    ),
                )

    def deletegroup(self, ip: str, group: DeleteGroup_Input):
        """
        Csoport törlése titkosított csoportazonosító alapján.

        Args:
            ip (str): A hívó IP címe.
            group (DeleteGroup): A törlendő csoport titkosított `group_id` mezővel.

        Returns:
            dict[str, str] | None:
                - Siker esetén törlési státusz üzenet.
                - `None`, ha a törlő utility nem ad `True` választ.

        Raises:
            ValidationError: Ha a `group_id` dekódolása sikertelen.
            RecordNotFoundError: Ha a csoport nem létezik.

        Example:
            ```python
            service = Group()
            payload = DeleteGroup_Input(group_id="encrypted-group-id")
            response = service.deletegroup(ip="203.0.113.10", group=payload)
            ```
        """
        en_group_id = group.group_id
        group_id = GroupID().decode(en_group_id)
        result = DeleteGroup(ip=ip, group_id=group_id)
        if result:
            return {"message": f"Csoport sikeresen törölve: group_id:{en_group_id}"}

    def modifygroupbase(self, ip: str, group: ModifyGroupBase_Input):
        """
        Csoport alapadatainak módosítása (`group_name`, `group_description`).

        Args:
            ip (str): A hívó IP címe.
            group (ModifyGroupBase): Titkosított `group_id` és módosítandó mezők.

        Returns:
            dict[str, str | None]:
                - `{"modified": "<statusz üzenet>"}` sikeres módosításkor.

        Raises:
            ValidationError: Ha a `group_id` dekódolása hibás.
            RecordNotFoundError: Ha a csoport nem létezik.
            AppError: Ha egyik módosítható mező sincs megadva.

        Example:
            ```python
            service = Group()
            payload = ModifyGroupBase_Input(
                group_id="encrypted-group-id",
                group_name="New name",
                group_description="New description",
            )
            response = service.modifygroupbase(ip="203.0.113.10", group=payload)
            ```
        """
        en_group_id = group.group_id
        group_id = GroupID().decode(en_group_id)
        result = ModifyGroup(
            ip=ip,
            group_id=group_id,
            group_name=group.group_name,
            group_description=group.group_description)
        return {"modified": result}

    def createaddusertogroup(self, ip: str, group: CreateAddUserToGroup_Input):
        """
        Felhasználó hozzáadása egy csoporthoz titkosított azonosítók alapján.

        Args:
            ip (str): A hívó IP címe.
            group (CreateAddUserToGroup): Titkosított `group_id` és `user_id`.

        Returns:
            dict[str, str] | None:
                - `{"Message": "Sikeres hozzá lett adva."}` sikeres létrehozáskor.
                - `None`, ha a létrehozó utility nem ad vissza UUID-t.

        Raises:
            ValidationError: Ha bármelyik titkosított azonosító dekódolása hibás.
            DatabaseRecordError: Duplikált tagság esetén.
            DatabaseError: Egyéb adatbázishiba esetén.

        Example:
            ```python
            service = Group()
            payload = CreateAddUserToGroup_Input(
                group_id="encrypted-group-id",
                user_id="encrypted-user-id",
            )
            response = service.createaddusertogroup(ip="203.0.113.10", group=payload)
            ```
        """
        en_group_id = group.group_id
        group_id = GroupID().decode(en_group_id)
        user_id = UserID().decode(group.user_id)
        result = CreateGroupMember(ip=ip, group_id=group_id, user_id=user_id)
        if isinstance(result, UUID):  # pyright: ignore[reportUnnecessaryIsInstance]
            group_name = GetGroupName(ip=ip, group_id=group_id)
            if isinstance(group_name, str):
                msg = CreateAddUserToGroup_Notifiers(
                    receiver_user_id=user_id, group_name=group_name).with_context(group_id=group_id)
                asyncio.run(Notifiers(ip=ip, types=["mail", "push", "telegram"], message_obj=msg)())
                return {"Message": "Sikeres hozzá lett adva."}

    def deleteremoveuserfromgroup(self, ip: str, group: DeleteRemoveUserFromGroup_Input):
        en_group_id = group.group_id
        en_user_id = group.user_id
        group_id = GroupID().decode(en_group_id)
        user_id = UserID().decode(en_user_id)
        group_member_id = GetGroupMemberIDFromGroupIDAndUserID(
            ip=ip, group_id=group_id, user_id=user_id)
        if isinstance(group_member_id, UUID):
            result = DeleteGroupMember(ip=ip, group_member_id=group_member_id)
            if result:
                self.__send_user_removed_notification(ip=ip, group_id=group_id, user_id=user_id)
                return {"message": "Felhasználó eltávolítva a csoportból."}

    @staticmethod
    def __send_user_removed_notification(ip: str, group_id: UUID, user_id: UUID) -> None:
        group_name = GetGroupName(ip=ip, group_id=group_id)
        if not isinstance(group_name, str):
            return
        try:
            notifier = UserRemovedFromGroup(
                receiver_user_id=user_id,
                group_name=group_name,
            ).with_context(group_id=group_id)
            asyncio.run(Notifiers(ip=ip, types=["mail", "push", "telegram"], message_obj=notifier)())
        except Exception as e:
            logger.error(
                ip=ip,
                e=f"(USER_ID:{user_id} GROUP_ID:{group_id}) User removed notification send failed. {e}")

    @staticmethod
    def _notification_actor_id(ip: str, access_token: str) -> UUID | None:
        """A kiváltó felhasználó (a saját műveletéről nem kap értesítést). A route már hitelesítette a tokent;
        ha a feloldás mégis elbukik, az értesítés ettől még kimegy (csak a kiváltó kihagyása marad el)."""
        try:
            return AccessTokenUserID(ip=ip, access_token=access_token)
        except Exception as e:
            logger.warning(ip, e=f"Az értesítés kiváltója nem oldható fel. {e}")
            return None

    @staticmethod
    def __send_event_invitation_notification(
        ip: str, group_id: UUID, db_event: group_calendar_event_model.GroupCalendarEvent,
        invited_user_id: UUID, invited_by_user_id: UUID,
    ) -> None:
        # Az értesítés hibája (akár a csoportnév lekérdezése) nem buktathatja el a már létrejött meghívást.
        try:
            group_name = GetGroupName(ip=ip, group_id=group_id)
            if not isinstance(group_name, str):
                return
            event_date = db_event.start_at.strftime("%Y-%m-%d %H:%M") if db_event.start_at else ""
            notifier = EventInvitationReceived(
                receiver_user_id=[invited_user_id],
                event_title=db_event.name or "",
                event_date=event_date,
                group_name=group_name,
                inviter_name=GetUserFullName(ip=ip, user_id=invited_by_user_id) or "",
                event_location=db_event.location,
            ).with_context(
                group_id=group_id, entity_type="event", entity_id=db_event.id,
                actor_user_id=invited_by_user_id, dedupe_key=f"event_invitation:{db_event.id}")
            asyncio.run(Notifiers(ip=ip, types=["mail", "push", "telegram"], message_obj=notifier)())
        except Exception as e:
            logger.error(
                ip=ip,
                e=f"(GROUP_ID:{group_id} EVENT_ID:{db_event.id}) Event invitation notification send failed. {e}")

    @staticmethod
    def __send_new_group_event_notification(
        ip: str, group_id: UUID, group_calendar_id: UUID, group_calendar_event_id: UUID,
        actor_user_id: UUID | None = None,
    ) -> None:
        group_name = GetGroupName(ip=ip, group_id=group_id)
        if not isinstance(group_name, str):
            return
        calendar_name = GetGroupCalendarNameFromGroupCalendarID(
            ip=ip, group_calendar_id=group_calendar_id)
        if not isinstance(calendar_name, str):
            return
        from services.group.utils.get.calendar.event.name import GetGroupCalendarEventName
        from services.group.utils.get.calendar.event.start_at import GetGroupCalendarEventStartAt
        try:
            event_name = GetGroupCalendarEventName(
                ip=ip, group_calendar_event_id=group_calendar_event_id)
            event_start = GetGroupCalendarEventStartAt(
                ip=ip, group_calendar_event_id=group_calendar_event_id)
        except Exception:
            return
        event_date = event_start.strftime("%Y-%m-%d %H:%M") if event_start else ""
        member_ids = GetGroupMemberAllFromGroupID(ip=ip, group_id=group_id)
        if not member_ids:
            return
        try:
            notifier = NewGroupEventInCalendar(
                receiver_user_id=member_ids,
                calendar_name=calendar_name,
                group_name=group_name,
                event_name=event_name,
                event_date=event_date,
            ).with_context(
                group_id=group_id, entity_type="event", entity_id=group_calendar_event_id,
                actor_user_id=actor_user_id)
            asyncio.run(Notifiers(ip=ip, types=["mail", "push", "telegram"], message_obj=notifier)())
        except Exception as e:
            logger.error(
                ip=ip,
                e=f"(GROUP_ID:{group_id}) New group event notification send failed. {e}")

    @staticmethod
    def __send_event_modified_notifications(
        ip: str, group_id: UUID, group_calendar_id: UUID,
        group_calendar_event_id: UUID, old_event: group_calendar_event_model.GroupCalendarEvent, new_params: group_calendar_event_model.GroupCalendarEvent,
        actor_user_id: UUID | None = None,
    ) -> None:
        group_name = GetGroupName(ip=ip, group_id=group_id)
        if not isinstance(group_name, str):
            return
        calendar_name = GetGroupCalendarNameFromGroupCalendarID(
            ip=ip, group_calendar_id=group_calendar_id)
        if not isinstance(calendar_name, str):
            return
        old_start = old_event.start_at
        old_end = old_event.end_at
        new_start = new_params.start_at
        new_end = new_params.end_at
        date_changed = (
            (new_start is not None and new_start != old_start) or
            (new_end is not None and new_end != old_end)
        )
        member_ids = GetGroupMemberAllFromGroupID(ip=ip, group_id=group_id)
        if not member_ids:
            return
        try:
            if date_changed:
                old_date_str = old_start.strftime("%Y-%m-%d %H:%M") if old_start else ""
                new_date_str = new_start.strftime("%Y-%m-%d %H:%M") if new_start else (
                    new_end.strftime("%Y-%m-%d %H:%M") if new_end else ""
                )
                notifier = EventDateModified(
                    receiver_user_id=member_ids,
                    event_title=old_event.name or "",
                    old_date=old_date_str,
                    new_date=new_date_str,
                    fullname=group_name,
                    event_location=old_event.location,
                ).with_context(
                    group_id=group_id, entity_type="event", entity_id=group_calendar_event_id,
                    actor_user_id=actor_user_id)
                asyncio.run(Notifiers(ip=ip, types=["mail", "push", "telegram"], message_obj=notifier)())
            else:
                notifier = EventModified(
                    receiver_user_id=member_ids,
                    event_title=old_event.name or "",
                    fullname=group_name,
                    event_location=old_event.location,
                    calendar_name=calendar_name,
                ).with_context(
                    group_id=group_id, entity_type="event", entity_id=group_calendar_event_id,
                    actor_user_id=actor_user_id)
                asyncio.run(Notifiers(ip=ip, types=["mail", "push", "telegram"], message_obj=notifier)())
        except Exception as e:
            logger.error(
                ip=ip,
                e=f"(GROUP_ID:{group_id}) Event modified notification send failed. {e}")

    @staticmethod
    def __send_event_deleted_notification(
        ip: str, group_id: UUID, group_calendar_id: UUID, old_event: group_calendar_event_model.GroupCalendarEvent,
        actor_user_id: UUID | None = None,
    ) -> None:
        group_name = GetGroupName(ip=ip, group_id=group_id)
        if not isinstance(group_name, str):
            return
        member_ids = GetGroupMemberAllFromGroupID(ip=ip, group_id=group_id)
        if not member_ids:
            return
        event_date = old_event.start_at.strftime("%Y-%m-%d %H:%M") if old_event.start_at else ""
        try:
            notifier = EventDeleted(
                receiver_user_id=member_ids,
                event_title=old_event.name or "",
                event_date=event_date,
                fullname=group_name,
                event_location=old_event.location,
            ).with_context(
                group_id=group_id, entity_type="event", entity_id=old_event.id, actor_user_id=actor_user_id)
            asyncio.run(Notifiers(ip=ip, types=["mail", "push", "telegram"], message_obj=notifier)())
        except Exception as e:
            logger.error(
                ip=ip,
                e=f"(GROUP_ID:{group_id}) Event deleted notification send failed. {e}")

    @staticmethod
    def _to_uuid(ip: str, raw_value: str, field_name: str) -> UUID:
        try:
            return UUID(raw_value)
        except ValueError as exc:
            raise AppError(
                ip=ip,
                message=f"A '{field_name}' mezo nem ervenyes UUID: {raw_value}",
            ) from exc

    @staticmethod
    def _serialize_group_calendar_event(
        db_event: group_calendar_event_model.GroupCalendarEvent,
    ) -> dict[str, object]:
        return serialize_group_calendar_event(db_event)

    @staticmethod
    def _serialize_event_rsvp(ip: str, db_rsvp: event_rsvp_model.EventRsvp) -> dict[str, object]:
        return {
            "event_rsvp_id": str(db_rsvp.id),
            "group_calendar_event_id": str(db_rsvp.event_id),
            "user_id": UserID().encode(user_id=db_rsvp.user_id),
            "user_full_name": GetUserFullName(ip=ip, user_id=db_rsvp.user_id),
            "status": db_rsvp.status,
            "responded_at": db_rsvp.responded_at.isoformat() if db_rsvp.responded_at is not None else None,
            "modified_at": db_rsvp.modified_at.isoformat() if db_rsvp.modified_at is not None else None,
        }

    @staticmethod
    def _serialize_event_attendance(ip: str, db_attendance: event_attendance_model.EventAttendance) -> dict[str, object]:
        return {
            "event_attendance_id": str(db_attendance.id),
            "group_calendar_event_id": str(db_attendance.event_id),
            "user_id": UserID().encode(user_id=db_attendance.user_id),
            "user_full_name": GetUserFullName(ip=ip, user_id=db_attendance.user_id),
            "attended": db_attendance.attended,
            "source": db_attendance.source,
            "marked_by_user_id": UserID().encode(user_id=db_attendance.marked_by_user_id),
            "marked_by_full_name": GetUserFullName(ip=ip, user_id=db_attendance.marked_by_user_id),
            "note": db_attendance.note,
            "created_at": db_attendance.created_at.isoformat() if db_attendance.created_at is not None else None,
            "modified_at": db_attendance.modified_at.isoformat() if db_attendance.modified_at is not None else None,
        }

    @staticmethod
    def _serialize_event_invitation(ip: str, db_invitation: event_invitation_model.EventInvitation) -> dict[str, object]:
        return {
            "event_invitation_id": str(db_invitation.id),
            "group_calendar_event_id": str(db_invitation.event_id),
            "invited_user_id": UserID().encode(user_id=db_invitation.invited_user_id),
            "invited_user_full_name": GetUserFullName(ip=ip, user_id=db_invitation.invited_user_id),
            "invited_by_user_id": UserID().encode(user_id=db_invitation.invited_by_user_id),
            "invited_by_full_name": GetUserFullName(ip=ip, user_id=db_invitation.invited_by_user_id),
            "status": db_invitation.status,
            "created_at": db_invitation.created_at.isoformat() if db_invitation.created_at is not None else None,
            "responded_at": (
                db_invitation.responded_at.isoformat() if db_invitation.responded_at is not None else None
            ),
        }

    def _ensure_group_exists(self, ip: str, group_id: UUID) -> None:
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_group = (
                        Session.query(groups_model.Groups)
                        .filter(groups_model.Groups.id == group_id)
                        .first()
                    )
                    if db_group is None:
                        raise RecordNotFoundError(
                            ip=ip,
                            message=f"(GROUP_ID:{group_id}) Csoport nem talalhato.",
                        )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(GROUP_ID:{group_id}) Varatlan adatbazishiba a csoport "
                        f"ellenorzese soran: {exc}"
                    ),
                )

    def _ensure_group_calendar_belongs_to_group(
        self,
        ip: str,
        group_id: UUID,
        group_calendar_id: UUID,
    ) -> group_calendar_model.GroupCalendar:
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_group_calendar = (
                        Session.query(group_calendar_model.GroupCalendar)
                        .filter(
                            group_calendar_model.GroupCalendar.id == group_calendar_id,
                            group_calendar_model.GroupCalendar.group_id == group_id,
                        )
                        .first()
                    )
                    if db_group_calendar is None:
                        raise RecordNotFoundError(
                            ip=ip,
                            message=(
                                f"(GROUP_ID:{group_id} GROUP_CALENDAR_ID:{group_calendar_id}) "
                                "A csoportnaptar nem talalhato ebben a csoportban."
                            ),
                        )
                    return db_group_calendar
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(GROUP_ID:{group_id} GROUP_CALENDAR_ID:{group_calendar_id}) "
                        f"Varatlan adatbazishiba a csoportnaptar ellenorzese soran: {exc}"
                    ),
                )

    def _ensure_group_calendar_event_belongs_to_calendar(
        self,
        ip: str,
        group_calendar_id: UUID,
        group_calendar_event_id: UUID,
    ) -> group_calendar_event_model.GroupCalendarEvent:
        with SessionLocal() as Session:
            try:
                db_group_calendar_event = (
                    Session.query(group_calendar_event_model.GroupCalendarEvent)
                    .filter(
                        group_calendar_event_model.GroupCalendarEvent.id
                        == group_calendar_event_id,
                        group_calendar_event_model.GroupCalendarEvent.calendar_id
                        == group_calendar_id,
                    )
                    .first()
                )
                if db_group_calendar_event is None:
                    raise RecordNotFoundError(
                        ip=ip,
                        message=(
                            f"(GROUP_CALENDAR_ID:{group_calendar_id} "
                            f"GROUP_CALENDAR_EVENT_ID:{group_calendar_event_id}) "
                            "A naptaresemeny nem talalhato a csoportnaptarban."
                        ),
                    )
                return db_group_calendar_event
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(GROUP_CALENDAR_ID:{group_calendar_id} "
                        f"GROUP_CALENDAR_EVENT_ID:{group_calendar_event_id}) "
                        f"Varatlan adatbazishiba a naptaresemeny ellenorzese soran: {exc}"
                    ),
                )

    def _ensure_group_calendar_event_belongs_to_group(
        self,
        ip: str,
        group_id: UUID,
        group_calendar_event_id: UUID,
    ) -> group_calendar_event_model.GroupCalendarEvent:
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_group_calendar_event = (
                        Session.query(group_calendar_event_model.GroupCalendarEvent)
                        .join(
                            group_calendar_model.GroupCalendar,
                            group_calendar_model.GroupCalendar.id
                            == group_calendar_event_model.GroupCalendarEvent.calendar_id,
                        )
                        .filter(
                            group_calendar_event_model.GroupCalendarEvent.id
                            == group_calendar_event_id,
                            group_calendar_model.GroupCalendar.group_id == group_id,
                        )
                        .first()
                    )
                    if db_group_calendar_event is None:
                        raise RecordNotFoundError(
                            ip=ip,
                            message=(
                                f"(GROUP_ID:{group_id} GROUP_CALENDAR_EVENT_ID:{group_calendar_event_id}) "
                                "A naptaresemeny nem talalhato ebben a csoportban."
                            ),
                        )
                    # Expunge, mielott a `with Session.begin()` blokk lezarasakor a commit
                    # lejartna (expire) tenne az attributumokat - a hivo a lezart session
                    # utan is olvassa a `.kind` mezot (pl. `_ensure_event_is_single_kind`).
                    Session.expunge(db_group_calendar_event)
                    return db_group_calendar_event
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(GROUP_ID:{group_id} GROUP_CALENDAR_EVENT_ID:{group_calendar_event_id}) "
                        f"Varatlan adatbazishiba a naptaresemeny ellenorzese soran: {exc}"
                    ),
                )

    @staticmethod
    def _ensure_event_is_single_kind(
        ip: str, db_event: group_calendar_event_model.GroupCalendarEvent,
    ) -> None:
        if db_event.kind != AllowedOptions.SINGLE.value:
            raise BusinessRuleError(
                ip=ip,
                message=(
                    "Az RSVP/jelenlet/felkeres funkcio jelenleg csak SINGLE tipusu "
                    f"esemenyekhez erheto el. (GROUP_CALENDAR_EVENT_ID:{db_event.id} KIND:{db_event.kind})"
                ),
            )

    def _ensure_user_is_group_member(self, ip: str, group_id: UUID, user_id: UUID) -> None:
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_member = (
                        Session.query(group_members_models.GroupMembers)
                        .filter(
                            group_members_models.GroupMembers.group_id == group_id,
                            group_members_models.GroupMembers.user_id == user_id,
                        )
                        .first()
                    )
                    if db_member is None:
                        raise RecordNotFoundError(
                            ip=ip,
                            message=(
                                f"(GROUP_ID:{group_id} USER_ID:{user_id}) "
                                "A felhasznalo nem tagja a csoportnak."
                            ),
                        )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(GROUP_ID:{group_id} USER_ID:{user_id}) "
                        f"Varatlan adatbazishiba a csoporttagsag ellenorzese soran: {exc}"
                    ),
                )

    def seteventrsvp(self, ip: str, group: SetEventRsvp_Input):
        en_group_id = group.group_id
        group_id = GroupID().decode(en_group_id)
        group_calendar_event_id = self._to_uuid(
            ip=ip, raw_value=group.group_calendar_event_id, field_name="group_calendar_event_id",
        )
        db_event = self._ensure_group_calendar_event_belongs_to_group(
            ip=ip, group_id=group_id, group_calendar_event_id=group_calendar_event_id,
        )
        self._ensure_event_is_single_kind(ip=ip, db_event=db_event)
        user_id = AccessTokenUserID(ip=ip, access_token=group.Bearer)

        SetEventRsvp(
            ip=ip, event_id=group_calendar_event_id, user_id=user_id, status=group.status,
        )
        return {
            "message": "RSVP mentve.",
            "group_id": en_group_id,
            "group_calendar_event_id": group.group_calendar_event_id,
            "status": group.status,
        }

    def geteventrsvp(self, ip: str, group: GetEventRsvp_Input):
        en_group_id = group.group_id
        group_id = GroupID().decode(en_group_id)
        group_calendar_event_id = self._to_uuid(
            ip=ip, raw_value=group.group_calendar_event_id, field_name="group_calendar_event_id",
        )
        db_event = self._ensure_group_calendar_event_belongs_to_group(
            ip=ip, group_id=group_id, group_calendar_event_id=group_calendar_event_id,
        )
        self._ensure_event_is_single_kind(ip=ip, db_event=db_event)

        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_rsvps = (
                        Session.query(event_rsvp_model.EventRsvp)
                        .filter(event_rsvp_model.EventRsvp.event_id == group_calendar_event_id)
                        .all()
                    )
                    return [self._serialize_event_rsvp(ip=ip, db_rsvp=db_rsvp) for db_rsvp in db_rsvps]
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(GROUP_ID:{group_id} GROUP_CALENDAR_EVENT_ID:{group_calendar_event_id}) "
                        f"Varatlan adatbazishiba az RSVP lista lekerdezese soran: {exc}"
                    ),
                )

    def markeventattendance(self, ip: str, group: MarkEventAttendance_Input):
        en_group_id = group.group_id
        group_id = GroupID().decode(en_group_id)
        group_calendar_event_id = self._to_uuid(
            ip=ip, raw_value=group.group_calendar_event_id, field_name="group_calendar_event_id",
        )
        db_event = self._ensure_group_calendar_event_belongs_to_group(
            ip=ip, group_id=group_id, group_calendar_event_id=group_calendar_event_id,
        )
        self._ensure_event_is_single_kind(ip=ip, db_event=db_event)
        target_user_id = UserID().decode(group.user_id)
        self._ensure_user_is_group_member(ip=ip, group_id=group_id, user_id=target_user_id)
        marked_by_user_id = AccessTokenUserID(ip=ip, access_token=group.Bearer)

        MarkEventAttendance(
            ip=ip,
            event_id=group_calendar_event_id,
            user_id=target_user_id,
            attended=group.attended,
            marked_by_user_id=marked_by_user_id,
            note=group.note,
        )
        return {
            "message": "Jelenlet jelolve.",
            "group_id": en_group_id,
            "group_calendar_event_id": group.group_calendar_event_id,
            "user_id": group.user_id,
            "attended": group.attended,
        }

    def geteventattendance(self, ip: str, group: GetEventAttendance_Input):
        en_group_id = group.group_id
        group_id = GroupID().decode(en_group_id)
        group_calendar_event_id = self._to_uuid(
            ip=ip, raw_value=group.group_calendar_event_id, field_name="group_calendar_event_id",
        )
        db_event = self._ensure_group_calendar_event_belongs_to_group(
            ip=ip, group_id=group_id, group_calendar_event_id=group_calendar_event_id,
        )
        self._ensure_event_is_single_kind(ip=ip, db_event=db_event)

        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_attendances = (
                        Session.query(event_attendance_model.EventAttendance)
                        .filter(event_attendance_model.EventAttendance.event_id == group_calendar_event_id)
                        .all()
                    )
                    return [
                        self._serialize_event_attendance(ip=ip, db_attendance=db_attendance)
                        for db_attendance in db_attendances
                    ]
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(GROUP_ID:{group_id} GROUP_CALENDAR_EVENT_ID:{group_calendar_event_id}) "
                        f"Varatlan adatbazishiba a jelenleti lista lekerdezese soran: {exc}"
                    ),
                )

    def createeventinvitation(self, ip: str, group: CreateEventInvitation_Input):
        en_group_id = group.group_id
        group_id = GroupID().decode(en_group_id)
        group_calendar_event_id = self._to_uuid(
            ip=ip, raw_value=group.group_calendar_event_id, field_name="group_calendar_event_id",
        )
        db_event = self._ensure_group_calendar_event_belongs_to_group(
            ip=ip, group_id=group_id, group_calendar_event_id=group_calendar_event_id,
        )
        self._ensure_event_is_single_kind(ip=ip, db_event=db_event)
        invited_user_id = UserID().decode(group.invited_user_id)
        self._ensure_user_is_group_member(ip=ip, group_id=group_id, user_id=invited_user_id)
        invited_by_user_id = AccessTokenUserID(ip=ip, access_token=group.Bearer)

        CreateEventInvitation(
            ip=ip,
            event_id=group_calendar_event_id,
            invited_user_id=invited_user_id,
            invited_by_user_id=invited_by_user_id,
        )
        self.__send_event_invitation_notification(
            ip=ip, group_id=group_id, db_event=db_event,
            invited_user_id=invited_user_id, invited_by_user_id=invited_by_user_id,
        )
        return {
            "message": "Felkeres letrehozva.",
            "group_id": en_group_id,
            "group_calendar_event_id": group.group_calendar_event_id,
            "invited_user_id": group.invited_user_id,
        }

    def respondeventinvitation(self, ip: str, group: RespondEventInvitation_Input):
        en_group_id = group.group_id
        group_id = GroupID().decode(en_group_id)
        group_calendar_event_id = self._to_uuid(
            ip=ip, raw_value=group.group_calendar_event_id, field_name="group_calendar_event_id",
        )
        user_id = AccessTokenUserID(ip=ip, access_token=group.Bearer)
        self.respond_event_invitation_core(
            ip=ip, group_id=group_id, group_calendar_event_id=group_calendar_event_id,
            user_id=user_id, status=group.status,
        )
        return {
            "message": "Felkeres megvalaszolva.",
            "group_id": en_group_id,
            "group_calendar_event_id": group.group_calendar_event_id,
            "status": group.status,
        }

    def respond_event_invitation_core(
        self, ip: str, group_id: UUID, group_calendar_event_id: UUID, user_id: UUID, status: str,
    ) -> None:
        """A meghívás megválaszolásának egyetlen kódútja: a REST route és az inbox-akció is ezt hívja.

        A hívó jogosultságát (csoporttagság + `group.calendar.event.rsvp`) a hívási oldal ellenőrzi: a REST-en a
        `RequiredGroupPermissions` dekorátor, az inboxon az akció-kezelő élő kiértékelése."""
        db_event = self._ensure_group_calendar_event_belongs_to_group(
            ip=ip, group_id=group_id, group_calendar_event_id=group_calendar_event_id,
        )
        self._ensure_event_is_single_kind(ip=ip, db_event=db_event)
        closed_reason = EventResponseClosedReason(db_event)
        if closed_reason is not None:
            raise BusinessRuleError(
                ip=ip,
                message=(
                    f"(GROUP_CALENDAR_EVENT_ID:{group_calendar_event_id} REASON:{closed_reason}) "
                    "Lemondott vagy mar elkezdodott esemeny felkeresere nem lehet valaszolni."
                ),
                client_message="Erre az eseményre már nem lehet válaszolni.",
            )

        RespondEventInvitation(
            ip=ip,
            event_id=group_calendar_event_id,
            invited_user_id=user_id,
            status=status,
        )
        # Elfogadaskor a felkeres automatikusan GOING RSVP-t is letrehoz; ez szandekosan
        # itt, a facade-ban tortenik, nem a RespondEventInvitation utilban, hogy a ket
        # domain (felkeres <-> RSVP) osszefonasa egy athataro helyen legyen kezelve.
        # Elutasitaskor NOT_GOING, hogy ne maradjon elavult GOING/MAYBE valasz.
        SetEventRsvp(
            ip=ip,
            event_id=group_calendar_event_id,
            user_id=user_id,
            status="GOING" if status == "ACCEPTED" else "NOT_GOING",
        )

    def geteventinvitation(self, ip: str, group: GetEventInvitation_Input):
        en_group_id = group.group_id
        group_id = GroupID().decode(en_group_id)
        group_calendar_event_id = self._to_uuid(
            ip=ip, raw_value=group.group_calendar_event_id, field_name="group_calendar_event_id",
        )
        db_event = self._ensure_group_calendar_event_belongs_to_group(
            ip=ip, group_id=group_id, group_calendar_event_id=group_calendar_event_id,
        )
        self._ensure_event_is_single_kind(ip=ip, db_event=db_event)

        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_invitations = (
                        Session.query(event_invitation_model.EventInvitation)
                        .filter(event_invitation_model.EventInvitation.event_id == group_calendar_event_id)
                        .all()
                    )
                    return [
                        self._serialize_event_invitation(ip=ip, db_invitation=db_invitation)
                        for db_invitation in db_invitations
                    ]
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(GROUP_ID:{group_id} GROUP_CALENDAR_EVENT_ID:{group_calendar_event_id}) "
                        f"Varatlan adatbazishiba a felkeres lista lekerdezese soran: {exc}"
                    ),
                )

    def _caller_has_group_permission(self, group_id: UUID, user_id: UUID, permission_name: str) -> bool:
        with SessionLocal() as Session:
            db_link = (
                Session.query(group_role_permission_model.GroupRolePermission.id)
                .join(
                    group_members_models.GroupMembers,
                    group_members_models.GroupMembers.group_role_id
                    == group_role_permission_model.GroupRolePermission.group_role_id,
                )
                .join(
                    group_permissions_model.GroupPermissions,
                    group_permissions_model.GroupPermissions.id
                    == group_role_permission_model.GroupRolePermission.group_permission_id,
                )
                .filter(
                    group_members_models.GroupMembers.group_id == group_id,
                    group_members_models.GroupMembers.user_id == user_id,
                    group_permissions_model.GroupPermissions.name == permission_name,
                )
                .first()
            )
            return db_link is not None

    def geteventparticipants(self, ip: str, group: GetEventParticipants_Input):
        """Felhasznalonkenti osszevont nezet: meghivas + RSVP + jelenlet, `is_me` jelzessel.

        Adatminimalizalas: a masok meghivasi allapota csak `invite`, a jelenlet csak
        `attendance.read` joggal latszik; egyebkent `None`. A sajat sor mindig teljes.
        """
        group_id = GroupID().decode(group.group_id)
        event_id = self._to_uuid(
            ip=ip, raw_value=group.group_calendar_event_id, field_name="group_calendar_event_id",
        )
        db_event = self._ensure_group_calendar_event_belongs_to_group(
            ip=ip, group_id=group_id, group_calendar_event_id=event_id,
        )
        self._ensure_event_is_single_kind(ip=ip, db_event=db_event)
        me = AccessTokenUserID(ip=ip, access_token=group.Bearer)
        can_see_invites = self._caller_has_group_permission(group_id, me, "group.calendar.event.invite")
        can_see_attendance = self._caller_has_group_permission(group_id, me, "group.calendar.event.attendance.read")

        with SessionLocal() as Session:
            try:
                with Session.begin():
                    rsvps = {
                        r.user_id: r.status for r in Session.query(event_rsvp_model.EventRsvp)
                        .filter(event_rsvp_model.EventRsvp.event_id == event_id).all()
                    }
                    invitations = {
                        i.invited_user_id: i.status for i in Session.query(event_invitation_model.EventInvitation)
                        .filter(event_invitation_model.EventInvitation.event_id == event_id).all()
                        if can_see_invites or i.invited_user_id == me
                    }
                    attendances: dict[UUID, bool] = {}
                    if can_see_attendance:
                        attendances = {
                            a.user_id: a.attended for a in Session.query(event_attendance_model.EventAttendance)
                            .filter(event_attendance_model.EventAttendance.event_id == event_id).all()
                        }
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(GROUP_ID:{group_id} GROUP_CALENDAR_EVENT_ID:{event_id}) "
                        f"Varatlan adatbazishiba a resztvevok lekerdezese soran: {exc}"
                    ),
                )

        user_ids = set(rsvps) | set(invitations) | set(attendances)
        rows = [
            {
                "user_id": UserID().encode(user_id=uid),
                "user_full_name": GetUserFullName(ip=ip, user_id=uid),
                "is_me": uid == me,
                "invitation_status": invitations.get(uid),
                "rsvp_status": rsvps.get(uid),
                "attended": attendances.get(uid),
            }
            for uid in user_ids
        ]
        rows.sort(key=lambda r: (not r["is_me"], str(r["user_full_name"])))
        return rows

    def creategrouprole(self, ip: str, group: CreateGroupRole_Input):
        en_group_id = group.group_id
        group_id = GroupID().decode(en_group_id)
        group_role_id = CreateGroupRole(
            ip=ip,
            group_id=group_id,
            role_name=group.group_role_name,
            role_description=group.group_role_description,
        )
        return {
            "message": "Csoport szerepkor letrehozva.",
            "group_role": {
                "group_role_id": str(group_role_id),
                "group_id": en_group_id,
                "group_role_name": group.group_role_name,
                "group_role_description": group.group_role_description,
            },
        }

    def getgrouprole(self, ip: str, group: GetGroupRole_Input):
        en_group_id = group.group_id
        group_id = GroupID().decode(en_group_id)
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_group_roles = (
                        Session.query(group_roles_model.GroupRoles)
                        .filter(group_roles_model.GroupRoles.group_id == group_id)
                        .all()
                    )
                    if len(db_group_roles) == 0:
                        raise RecordNotFoundError(
                            ip=ip,
                            message=f"(GROUP_ID:{group_id}) Csoport szerepkor nem talalhato.",
                        )

                    group_role_ids = [group_role.id for group_role in db_group_roles]
                    role_permissions: dict[UUID, list[dict[str, str | None]]] = {
                        group_role_id: [] for group_role_id in group_role_ids
                    }
                    db_links = (
                        Session.query(
                            group_role_permission_model.GroupRolePermission.group_role_id,
                            group_permissions_model.GroupPermissions.id,
                            group_permissions_model.GroupPermissions.name,
                            group_permissions_model.GroupPermissions.description,
                        )
                        .join(
                            group_permissions_model.GroupPermissions,
                            group_permissions_model.GroupPermissions.id
                            == group_role_permission_model.GroupRolePermission.group_permission_id,
                        )
                        .filter(
                            group_role_permission_model.GroupRolePermission.group_role_id.in_(
                                group_role_ids
                            )
                        )
                        .all()
                    )
                    for (
                        group_role_id,
                        group_permission_id,
                        group_permission_name,
                        group_permission_description,
                    ) in db_links:
                        role_permissions[group_role_id].append(
                            {
                                "group_permission_id": str(group_permission_id),
                                "group_permission_name": group_permission_name,
                                "group_permission_description": group_permission_description,
                            }
                        )

                    return [
                        {
                            "group_role_id": str(group_role.id),
                            "group_id": GroupID().encode(group_role.group_id),
                            "group_role_name": group_role.name,
                            "group_role_description": group_role.description,
                            "group_permissions": role_permissions.get(group_role.id, []),
                        }
                        for group_role in db_group_roles
                    ]
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(GROUP_ID:{group_id}) Varatlan adatbazishiba tortent "
                        f"a csoport szerepkorok lekerdezese soran: {exc}"
                    ),
                )

    def modifygrouprole(self, ip: str, group: ModifyGroupRole_Input):
        en_group_id = group.group_id
        group_id = GroupID().decode(en_group_id)
        group_role_id = self._to_uuid(
            ip=ip,
            raw_value=group.group_role_id,
            field_name="group_role_id",
        )
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_group_role = (
                        Session.query(group_roles_model.GroupRoles)
                        .filter(
                            group_roles_model.GroupRoles.id == group_role_id,
                            group_roles_model.GroupRoles.group_id == group_id,
                        )
                        .first()
                    )
                    if db_group_role is None:
                        raise RecordNotFoundError(
                            ip=ip,
                            message=(
                                f"(GROUP_ID:{group_id} GROUP_ROLE_ID:{group_role_id}) "
                                "A csoportszerep nem talalhato ebben a csoportban."
                            ),
                        )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(GROUP_ID:{group_id} GROUP_ROLE_ID:{group_role_id}) "
                        f"Varatlan adatbazishiba a szerepkor ellenorzese soran: {exc}"
                    ),
                )

        result = ModifyRole(
            ip=ip,
            group_role_id=group_role_id,
            group_role_name=group.group_role_name,
            group_role_description=group.group_role_description,
        )
        return {"modified": result}

    def deletegrouprole(self, ip: str, group: DeleteGroupRole_Input):
        en_group_id = group.group_id
        group_id = GroupID().decode(en_group_id)
        group_role_id = self._to_uuid(
            ip=ip,
            raw_value=group.group_role_id,
            field_name="group_role_id",
        )
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_group_role = (
                        Session.query(group_roles_model.GroupRoles)
                        .filter(
                            group_roles_model.GroupRoles.id == group_role_id,
                            group_roles_model.GroupRoles.group_id == group_id,
                        )
                        .first()
                    )
                    if db_group_role is None:
                        raise RecordNotFoundError(
                            ip=ip,
                            message=(
                                f"(GROUP_ID:{group_id} GROUP_ROLE_ID:{group_role_id}) "
                                "A csoportszerep nem talalhato ebben a csoportban."
                            ),
                        )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(GROUP_ID:{group_id} GROUP_ROLE_ID:{group_role_id}) "
                        f"Varatlan adatbazishiba a szerepkor ellenorzese soran: {exc}"
                    ),
                )

        result = DeleteGroupRole(ip=ip, group_role_id=group_role_id)
        if result is True:
            return {
                "message": (
                    "Csoport szerepkor torolve."
                    f" group_id:{en_group_id} group_role_id:{group.group_role_id}"
                )
            }

    def getallgrouppermission(self, ip: str):
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_group_permissions = Session.query(
                        group_permissions_model.GroupPermissions
                    ).all()
                    if len(db_group_permissions) == 0:
                        raise RecordNotFoundError(
                            ip=ip,
                            message="Nincs egyetlen csoport jogosultsag sem a rendszerben.",
                        )
                    return [
                        {
                            "group_permission_id": str(permission.id),
                            "group_permission_name": permission.name,
                            "group_permission_description": permission.description,
                        }
                        for permission in db_group_permissions
                    ]
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        "Varatlan adatbazishiba tortent az osszes csoport "
                        f"jogosultsag lekerdezese soran: {exc}"
                    ),
                )

    def getusergrouppermission(
            self, ip: str, group: GetUserGroupPermission_Input) -> dict[str, bool]:
        bearer = group.Bearer
        user_id = AccessTokenUserID(ip=ip, access_token=bearer)

        group_id = GroupID().decode(group.group_id)

        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_member = (
                        Session.query(group_members_models.GroupMembers.group_role_id)
                        .filter(
                            group_members_models.GroupMembers.group_id == group_id,
                            group_members_models.GroupMembers.user_id == user_id,
                        )
                        .first()
                    )
                    if db_member is None:
                        raise PermissionDeniedError(
                            ip=ip,
                            message=(
                                "A felhasznalo nem tagja a csoportnak. "
                                f"(GROUP_ID:{group_id} USER_ID:{user_id})"
                            ),
                        )

                    group_role_id = db_member.group_role_id
                    if group_role_id is None:
                        raise MissingPrerequisites(
                            ip=ip,
                            message=(
                                "A felhasznalo csoporttag, de nincs hozza csoportszerepkor rendelve. "
                                f"(GROUP_ID:{group_id} USER_ID:{user_id})"
                            ),
                        )

                    db_group_role = (
                        Session.query(group_roles_model.GroupRoles.id)
                        .filter(
                            group_roles_model.GroupRoles.id == group_role_id,
                            group_roles_model.GroupRoles.group_id == group_id,
                        )
                        .first()
                    )
                    if db_group_role is None:
                        raise RecordNotFoundError(
                            ip=ip,
                            message=(
                                f"(GROUP_ID:{group_id} GROUP_ROLE_ID:{group_role_id}) "
                                "A csoportszerep nem talalhato ebben a csoportban."
                            ),
                        )

                    db_permissions = (
                        Session.query(
                            group_permissions_model.GroupPermissions.name,
                            group_role_permission_model.GroupRolePermission.id,
                        )
                        .outerjoin(
                            group_role_permission_model.GroupRolePermission,
                            and_(
                                group_role_permission_model.GroupRolePermission.group_permission_id
                                == group_permissions_model.GroupPermissions.id,
                                group_role_permission_model.GroupRolePermission.group_role_id
                                == group_role_id,
                            ),
                        )
                        .all()
                    )

                    return {
                        permission_name: role_permission_id is not None
                        for permission_name, role_permission_id in db_permissions
                    }
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(GROUP_ID:{group_id} USER_ID:{user_id}) Varatlan adatbazishiba "
                        f"a felhasznalo csoportjogainak lekerdezese soran: {exc}"
                    ),
                )

    def setfixedpermissionforgrouprole(self, ip: str, group: SetGroupRoleFixedPermission_Input):
        en_group_id = group.group_id
        group_id = GroupID().decode(en_group_id)
        group_role_id = self._to_uuid(
            ip=ip,
            raw_value=group.group_role_id,
            field_name="group_role_id",
        )
        requested_permission_ids = {
            self._to_uuid(
                ip=ip,
                raw_value=group_permission_id,
                field_name="group_permission_ids",
            )
            for group_permission_id in group.group_permission_ids
        }

        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_group_role = (
                        Session.query(group_roles_model.GroupRoles)
                        .filter(
                            group_roles_model.GroupRoles.id == group_role_id,
                            group_roles_model.GroupRoles.group_id == group_id,
                        )
                        .first()
                    )
                    if db_group_role is None:
                        raise RecordNotFoundError(
                            ip=ip,
                            message=(
                                f"(GROUP_ID:{group_id} GROUP_ROLE_ID:{group_role_id}) "
                                "A csoportszerep nem talalhato ebben a csoportban."
                            ),
                        )

                    if len(requested_permission_ids) != 0:
                        db_permissions = (
                            Session.query(group_permissions_model.GroupPermissions.id)
                            .filter(
                                group_permissions_model.GroupPermissions.id.in_(
                                    list(requested_permission_ids)
                                )
                            )
                            .all()
                        )
                        found_permission_ids = {permission.id for permission in db_permissions}
                        missing_permission_ids = requested_permission_ids - found_permission_ids
                        if len(missing_permission_ids) != 0:
                            missing_permission_ids_text = ", ".join(
                                sorted(str(permission_id)
                                       for permission_id in missing_permission_ids)
                            )
                            raise RecordNotFoundError(
                                ip=ip,
                                message=(
                                    "A kovetkezo group_permission_id nem talalhato: "
                                    f"{missing_permission_ids_text}"
                                ),
                            )

                    db_links = (
                        Session.query(group_role_permission_model.GroupRolePermission)
                        .filter(
                            group_role_permission_model.GroupRolePermission.group_role_id
                            == group_role_id
                        )
                        .all()
                    )
                    current_permission_ids = {
                        link.group_permission_id for link in db_links
                    }
                    permission_ids_to_add = requested_permission_ids - current_permission_ids
                    permission_ids_to_remove = current_permission_ids - requested_permission_ids

                    if len(permission_ids_to_remove) != 0:
                        (
                            Session.query(group_role_permission_model.GroupRolePermission)
                            .filter(
                                group_role_permission_model.GroupRolePermission.group_role_id
                                == group_role_id,
                                group_role_permission_model.GroupRolePermission.group_permission_id.in_(
                                    list(permission_ids_to_remove)
                                ),
                            )
                            .delete(synchronize_session=False)
                        )

                    for permission_id in permission_ids_to_add:
                        Session.add(
                            group_role_permission_model.GroupRolePermission(
                                group_role_id=group_role_id,
                                group_permission_id=permission_id,
                            )
                        )

                    return {
                        "message": "A csoportszerep fix jogosultsagai frissitve.",
                        "group_role_id": str(group_role_id),
                        "group_id": en_group_id,
                        "added_count": len(permission_ids_to_add),
                        "removed_count": len(permission_ids_to_remove),
                        "assigned_permission_ids": sorted(
                            str(permission_id)
                            for permission_id in requested_permission_ids
                        ),
                    }
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(GROUP_ID:{group_id} GROUP_ROLE_ID:{group_role_id}) "
                        f"Varatlan adatbazishiba a fix jogosultsag allitas soran: {exc}"
                    ),
                )

    def creategroupcalendar(self, ip: str, group: CreateGroupCalendar_Input):
        en_group_id = group.group_id
        group_id = GroupID().decode(en_group_id)
        self._ensure_group_exists(ip=ip, group_id=group_id)

        group_calendar_id = CreateGroupCalendar(
            ip=ip,
            group_id=group_id,
            calendar_name=group.calendar_name,
            calendar_description=group.calendar_description,
        )
        if isinstance(group_calendar_id, UUID):
            return {
                "message": "Csoport naptar letrehozva.",
                "group_calendar": {
                    "group_calendar_id": str(group_calendar_id),
                    "group_id": en_group_id,
                    "calendar_name": group.calendar_name,
                    "calendar_description": group.calendar_description,
                },
            }

    def getgroupcalendar(self, ip: str, group: GetGroupCalendar_Input):
        en_group_id = group.group_id
        group_id = GroupID().decode(en_group_id)
        self._ensure_group_exists(ip=ip, group_id=group_id)

        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_group_calendars = (
                        Session.query(group_calendar_model.GroupCalendar)
                        .filter(group_calendar_model.GroupCalendar.group_id == group_id)
                        .all()
                    )
                    return [
                        {
                            "group_calendar_id": str(db_group_calendar.id),
                            "group_id": en_group_id,
                            "calendar_name": db_group_calendar.calendar_name,
                            "calendar_description": db_group_calendar.calendar_description,
                            "created_at": db_group_calendar.created_at.isoformat(),
                            "modified_at": (
                                db_group_calendar.modified_at.isoformat()
                                if db_group_calendar.modified_at is not None
                                else None
                            ),
                        }
                        for db_group_calendar in db_group_calendars
                    ]
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(GROUP_ID:{group_id}) Varatlan adatbazishiba a csoport "
                        f"naptarak lekerdezese soran: {exc}"
                    ),
                )

    def modifygroupcalendar(self, ip: str, group: ModifyGroupCalendar_Input):
        en_group_id = group.group_id
        group_id = GroupID().decode(en_group_id)
        group_calendar_id = self._to_uuid(
            ip=ip,
            raw_value=group.group_calendar_id,
            field_name="group_calendar_id",
        )
        self._ensure_group_calendar_belongs_to_group(
            ip=ip,
            group_id=group_id,
            group_calendar_id=group_calendar_id,
        )
        result = ModifyGroupCalendar(
            ip=ip,
            group_calendar_id=group_calendar_id,
            calendar_name=group.calendar_name,
            calendar_description=group.calendar_description,
        )
        return {
            "message": "Csoport naptar modositva.",
            "group_calendar_id": str(group_calendar_id),
            "group_id": en_group_id,
            "modified": result,
        }

    def deletegroupcalendar(self, ip: str, group: DeleteGroupCalendar_Input):
        en_group_id = group.group_id
        group_id = GroupID().decode(en_group_id)
        group_calendar_id = self._to_uuid(
            ip=ip,
            raw_value=group.group_calendar_id,
            field_name="group_calendar_id",
        )
        self._ensure_group_calendar_belongs_to_group(
            ip=ip,
            group_id=group_id,
            group_calendar_id=group_calendar_id,
        )
        result = DeleteGroupCalendar(ip=ip, group_calendar_id=group_calendar_id)
        if result is True:
            return {
                "message": "Csoport naptar torolve.",
                "group_calendar_id": group.group_calendar_id,
                "group_id": en_group_id,
            }

    def creategroupcalendarevent(
        self,
        ip: str,
        group: CreateGroupCalendarEvent_Input,
        *,
        force_global: bool = False,
    ):
        en_group_id = group.group_id
        group_id = GroupID().decode(en_group_id)
        group_calendar_id = self._to_uuid(
            ip=ip,
            raw_value=group.group_calendar_id,
            field_name="group_calendar_id",
        )
        self._ensure_group_calendar_belongs_to_group(
            ip=ip,
            group_id=group_id,
            group_calendar_id=group_calendar_id,
        )
        if group.is_global and not force_global:
            raise AppError(
                ip=ip,
                message=(
                    "Globalis esemeny letrehozasahez a globalis event endpointot "
                    "hasznald."
                ),
            )

        parent_id = (
            self._to_uuid(ip=ip, raw_value=group.parent_id, field_name="parent_id")
            if group.parent_id is not None
            else None
        )
        original_start_at = group.original_start_at

        group_calendar_event_id = CreateGroupCalendarEvent(
            ip=ip,
            calendar_id=group_calendar_id,
            kind=group.kind,
            name=group.name,
            parent_id=parent_id,
            location=group.location,
            all_day=group.all_day,
            start_at=group.start_at,
            end_at=group.end_at,
            rrule=group.rrule,
            until_at=group.until_at,
            count_n=group.count_n,
            original_start_at=original_start_at,
            is_cancelled=group.is_cancelled,
            timezone=group.timezone,
            is_global=True if force_global else group.is_global,
        )
        self._ensure_group_calendar_event_belongs_to_calendar(
            ip=ip,
            group_calendar_id=group_calendar_id,
            group_calendar_event_id=group_calendar_event_id,
        )
        self.__send_new_group_event_notification(
            ip=ip,
            group_id=group_id,
            group_calendar_id=group_calendar_id,
            group_calendar_event_id=group_calendar_event_id,
            actor_user_id=self._notification_actor_id(ip=ip, access_token=group.Bearer),
        )
        return {
            "message": "Csoport naptar esemeny letrehozva.",
            "group_id": en_group_id,
            "group_calendar_event_id": str(group_calendar_event_id),
            "group_calendar_id": group.group_calendar_id,
            "is_global": True if force_global else group.is_global,
        }

    def getgroupcalendarevent(self, ip: str, group: GetGroupCalendarEvent_Input):
        en_group_id = group.group_id
        group_id = GroupID().decode(en_group_id)
        group_calendar_id = self._to_uuid(
            ip=ip,
            raw_value=group.group_calendar_id,
            field_name="group_calendar_id",
        )
        self._ensure_group_calendar_belongs_to_group(
            ip=ip,
            group_id=group_id,
            group_calendar_id=group_calendar_id,
        )

        with SessionLocal() as Session:
            try:
                with Session.begin():
                    query = Session.query(group_calendar_event_model.GroupCalendarEvent).filter(
                        group_calendar_event_model.GroupCalendarEvent.calendar_id == group_calendar_id
                    )
                    if not group.include_cancelled:
                        query = query.filter(
                            group_calendar_event_model.GroupCalendarEvent.is_cancelled.is_(False)
                        )
                    if group.only_global:
                        query = query.filter(
                            group_calendar_event_model.GroupCalendarEvent.is_global.is_(True)
                        )
                    db_group_calendar_events = query.all()
                    return [
                        self._serialize_group_calendar_event(db_event)
                        for db_event in db_group_calendar_events
                    ]
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(GROUP_ID:{group_id} GROUP_CALENDAR_ID:{group_calendar_id}) "
                        f"Varatlan adatbazishiba a naptaresemenyek lekerdezese soran: {exc}"
                    ),
                )

    def modifygroupcalendarevent(
        self,
        ip: str,
        group: ModifyGroupCalendarEvent_Input,
        *,
        force_global: bool = False,
    ):
        en_group_id = group.group_id
        group_id = GroupID().decode(en_group_id)
        group_calendar_id = self._to_uuid(
            ip=ip,
            raw_value=group.group_calendar_id,
            field_name="group_calendar_id",
        )
        group_calendar_event_id = self._to_uuid(
            ip=ip,
            raw_value=group.group_calendar_event_id,
            field_name="group_calendar_event_id",
        )
        self._ensure_group_calendar_belongs_to_group(
            ip=ip,
            group_id=group_id,
            group_calendar_id=group_calendar_id,
        )
        old_event_data = self._ensure_group_calendar_event_belongs_to_calendar(
            ip=ip,
            group_calendar_id=group_calendar_id,
            group_calendar_event_id=group_calendar_event_id,
        )
        if group.is_global is True and not force_global:
            raise AppError(
                ip=ip,
                message=(
                    "Globalisra allitashoz a globalis event modositasi endpointot hasznald."
                ),
            )

        calendar_id = (
            self._to_uuid(ip=ip, raw_value=group.calendar_id, field_name="calendar_id")
            if group.calendar_id is not None
            else None
        )
        parent_id = (
            self._to_uuid(ip=ip, raw_value=group.parent_id, field_name="parent_id")
            if group.parent_id is not None
            else None
        )
        result = ModifyGroupCalendarEvent(
            ip=ip,
            group_calendar_event_id=group_calendar_event_id,
            calendar_id=calendar_id,
            kind=group.kind,
            name=group.name,
            parent_id=parent_id,
            location=group.location,
            all_day=group.all_day,
            start_at=group.start_at,
            end_at=group.end_at,
            rrule=group.rrule,
            until_at=group.until_at,
            count_n=group.count_n,
            original_start_at=group.original_start_at,
            is_cancelled=group.is_cancelled,
            is_global=True if force_global else group.is_global,
            timezone=group.timezone,
        )
        self.__send_event_modified_notifications(
            ip=ip,
            group_id=group_id,
            group_calendar_id=group_calendar_id,
            group_calendar_event_id=group_calendar_event_id,
            old_event=old_event_data,
            new_params=group,
            actor_user_id=self._notification_actor_id(ip=ip, access_token=group.Bearer),
        )
        return {
            "message": "Csoport naptar esemeny modositva.",
            "group_id": en_group_id,
            "group_calendar_id": group.group_calendar_id,
            "group_calendar_event_id": group.group_calendar_event_id,
            "modified": result,
        }

    def deletegroupcalendarevent(self, ip: str, group: DeleteGroupCalendarEvent_Input):
        en_group_id = group.group_id
        group_id = GroupID().decode(en_group_id)
        group_calendar_id = self._to_uuid(
            ip=ip,
            raw_value=group.group_calendar_id,
            field_name="group_calendar_id",
        )
        group_calendar_event_id = self._to_uuid(
            ip=ip,
            raw_value=group.group_calendar_event_id,
            field_name="group_calendar_event_id",
        )
        self._ensure_group_calendar_belongs_to_group(
            ip=ip,
            group_id=group_id,
            group_calendar_id=group_calendar_id,
        )
        old_event_data = self._ensure_group_calendar_event_belongs_to_calendar(
            ip=ip,
            group_calendar_id=group_calendar_id,
            group_calendar_event_id=group_calendar_event_id,
        )
        result = DeleteGroupCalendarEvent(
            ip=ip,
            group_calendar_event_id=group_calendar_event_id,
        )
        if result is True:
            self.__send_event_deleted_notification(
                ip=ip,
                group_id=group_id,
                group_calendar_id=group_calendar_id,
                old_event=old_event_data,
                actor_user_id=self._notification_actor_id(ip=ip, access_token=group.Bearer),
            )
            return {
                "message": "Csoport naptar esemeny torolve.",
                "group_id": en_group_id,
                "group_calendar_id": group.group_calendar_id,
                "group_calendar_event_id": group.group_calendar_event_id,
            }

    def deleteglobalgroupcalendarevent(
            self, ip: str, group: DeleteGlobalGroupCalendarEvent_Input) -> dict[str, str] | None:
        group_calendar_event_id = self._to_uuid(
            ip=ip,
            raw_value=group.group_calendar_event_id,
            field_name="group_calendar_event_id",
        )
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_event = (
                        Session.query(group_calendar_event_model.GroupCalendarEvent)
                        .filter(group_calendar_event_model.GroupCalendarEvent.id == group_calendar_event_id)
                        .first()
                    )
                    if db_event is None:
                        raise RecordNotFoundError(
                            ip=ip,
                            message=f"(GROUP_CALENDAR_EVENT_ID:{group_calendar_event_id}) Globalis naptaresemeny nem talalhato.",
                        )
                    if db_event.is_global is not True:
                        raise PermissionDeniedError(
                            ip=ip,
                            message="Nincs jogosultsága ehhez a művelethez.",
                        )  # SECURITY FIX: VULN-004
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=f"(GROUP_CALENDAR_EVENT_ID:{group_calendar_event_id}) Varatlan adatbazishiba a globalis naptaresemeny ellenorzesekor: {exc}",
                )
        result = DeleteGroupCalendarEvent(
            ip=ip,
            group_calendar_event_id=group_calendar_event_id,
        )
        if result is True:
            return {
                "message": "Globalis csoport naptár esemény törölve.",
                "group_calendar_event_id": str(group_calendar_event_id),
            }

    def isExists(self, group_id: UUID) -> bool:
        """Ellenorzi, hogy letezik-e a megadott azonositoju csoport."""
        with SessionLocal() as Session:
            with Session.begin():
                db_group = (
                    Session.query(groups_model.Groups.id)
                    .filter(groups_model.Groups.id == group_id)
                    .first()
                )
                return db_group is not None
