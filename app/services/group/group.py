from uuid import UUID
from core import logger
import asyncio

from schemas.IN import CreateGroup as CrateGroup_Input
from schemas.IN import DeleteGroup as DeleteGroup_Input
from schemas.IN import GetUserGroup as GetUserGroup_Input
from schemas.IN import ModifyGroupBase as ModifyGroupBase_Input
from schemas.IN import CreateAddUserToGroup as CreateAddUserToGroup_Input 
from schemas.IN import DeleteRemoveUserFromGroup as DeleteRemoveUserFromGroup_Input

from schemas.JSON.group import GroupSchemas

from services.group.utils.create import CreateGroup
from services.group.utils.get import GroupID
from services.group.utils.delete import DeleteGroup, DeleteGroupMember
from utils.getuserid import GetUserId

from services.group.utils.get.member.group_member_all_group_from_user_id import GetGroupMemberAllGroupFromUserID
from services.group.utils.get.member.group_member_id_from_group_id_and_user_id import GetGroupMemberIDFromGroupIDAndUserID
from services.group.utils.get.member.group_member_len_from_group_id import GetGroupMemberLenFromGroupID
from services.group.utils.get.group_name import GetGroupName
from services.group.utils.get.group_description import GetGroupDescription
from services.group.utils.get.all_group import GetAllGroup
from services.group.utils.modify.group import ModifyGroup
from services.group.utils.create.member import CreateGroupMember
from services.user.utils.get.user_id_corver import UserID
from services.notifiers import Notifiers

from conf.notifiers.structures import CreateAddUserToGroup as CreateAddUserToGroup_Notifiers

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
        logger.info(False,e="Group service Initing")
    
    def creategroup(self,ip:str,group:CrateGroup_Input):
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
        result = CreateGroup(ip=ip,name=name,description=description)
        if isinstance(result,UUID):
            return {"message": "Csoport létrehozva."}

    def getusergroups(self,ip:str,group:GetUserGroup_Input):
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
        bearer = group.Bearer
        if isinstance(bearer,str):
            bearer = bearer.strip()
        if isinstance(bearer,str) and bearer:
            user_id = GetUserId(ip=ip,access_token=bearer)()
            if user_id is not None:
                encrypted_groups:list[dict[str,str|int|None]] = []
                raw_group_ids = GetGroupMemberAllGroupFromUserID(ip=ip,user_id=user_id)
                for group_id in raw_group_ids:
                    id = GroupID().encode(group_id)
                    name = GetGroupName(ip=ip,group_id=group_id)
                    description = GetGroupDescription(ip=ip,group_id=group_id)
                    member_number = GetGroupMemberLenFromGroupID(ip=ip,group_id=group_id)
                    if name:
                        encrypted_groups.append(GroupSchemas(id=id,name=name,description=description,member_number=member_number).to_dict())
                return encrypted_groups
    
    def getallgroup(self,ip:str):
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
    
    def deletegroup(self,ip:str,group:DeleteGroup_Input):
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
        result = DeleteGroup(ip=ip,group_id=group_id)
        if result == True:
            return {"message": f"Csoport sikeresen törölve: group_id:{en_group_id}"}

    def modifygroupbase(self,ip:str,group:ModifyGroupBase_Input):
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
        result = ModifyGroup(ip=ip,group_id=group_id,group_name=group.group_name,group_description=group.group_description)
        return {"modified":result}

    def createaddusertogroup(self,ip:str,group:CreateAddUserToGroup_Input):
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
        result = CreateGroupMember(ip=ip,group_id=group_id,user_id=user_id)
        if isinstance(result,UUID):  # pyright: ignore[reportUnnecessaryIsInstance]
            group_name = GetGroupName(ip=ip,group_id=group_id)
            if isinstance(group_name,str):
                msg = CreateAddUserToGroup_Notifiers(receiver_user_id=user_id,group_name=group_name)
                asyncio.run(Notifiers(ip=ip,types=["mail","push","telegram"],message_obj=msg)())
                return {"Message": "Sikeres hozzá lett adva."}

    def deleteremoveuserfromgroup(self,ip:str,group:DeleteRemoveUserFromGroup_Input):
        en_group_id = group.group_id
        en_user_id = group.user_id
        group_id = GroupID().decode(en_group_id)
        user_id = UserID().decode(en_user_id)
        group_member_id = GetGroupMemberIDFromGroupIDAndUserID(ip=ip,group_id=group_id,user_id=user_id)
        if isinstance(group_member_id,UUID):
            result = DeleteGroupMember(ip=ip,group_member_id=group_member_id)
            if result == True:
                return {"message": "Felhasználó eltávolítva a csoportból."}
