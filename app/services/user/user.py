from uuid import UUID
from services.user.utils.get.all_user_id import GetAllUserID
from services.user.utils.get.user_id_corver import UserID
from services.user.utils.get.user_fullname import GetUserFullName
from services.user.utils.get.user_role_name import GetUserRoleName
from services.user.utils.get.user_email import GetUserEmail
from core import RecordNotFoundError
from schemas.IN import UserEditProfileAdmin

class User():
    @classmethod
    def getalluseradminpanel(cls,ip:str,limit:int):
        """Public API: visszaadja az admin panel felhasználó listáját."""
        result:list[dict[str,str|UUID|None]]= []
        user_ids:list[UUID] = GetAllUserID(ip=ip,limit=limit)
        if user_ids:
            for user_id in user_ids:
                id = UserID().encode(user_id=user_id)
                fullname = GetUserFullName(ip=ip,user_id=user_id)
                rolename: str | None
                try:
                    rolename = GetUserRoleName(ip=ip,user_id=user_id)
                except RecordNotFoundError:
                    rolename = None
                email = GetUserEmail(ip=ip,user_id=user_id)
                result.append({"id":id,"fullname":fullname,"role_name":rolename,"email":email})
            return result
        else:
            raise RecordNotFoundError(
                ip=ip,
                message="Nincs elérhető felhasználó az admin panel listához.",
            )

    @classmethod
    def postedituserprofil(cls,ip:str,user:UserEditProfileAdmin):
        en_user_id = user.user_id
        user_id = UserID().decode(en_user_id)
        if user.username:
            