from uuid import UUID

from services.user.utils.get.all_user_id import GetAllUserID
from services.user.utils.get.user_id_corver import UserID
from services.user.utils.get.user_fullname import GetUserFullName
from services.user.utils.get.user_role_name import GetUserRoleName
from services.user.utils.get.user_email import GetUserEmail
from services.user.utils.modify.user_username import ModifyUserUsername
from services.user.utils.modify.user_email import ModifyUserEmail
from services.user.utils.modify.user_fullname import ModifyUserFullName
from services.user.utils.modify.user_is_2fa_enable import ModifyUserIs2faEnable
from services.user.utils.modify.user_totp_type import ModifyUserTotpType
from services.user.utils.modify.user_telegram_id import ModifyUserTelegramID
from services.user.utils.modify.user_password import ModifyUserPassword
from services.user.utils.modify.user_is_active import ModifyUserIsActive
from services.user.utils.modify.user_email_verified import ModifyUserEmailVerified
from services.user.utils.modify.user_role_id import ModifyUserRoleID
from services.auth.auth_utils import PasswordPolicy
from services.role.roleid import RoleID
from services.role.utils.checkroleexits import CheckRoleExits
from utils.checkuseridexists import CheckUserIdExists
from core import (
    RecordNotFoundError,
    passwordmanger,
    UserNotFoundError,
    logger
    )
from schemas.IN import UserEditProfileAdmin, GetUserEditProfilAdmin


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
    def postadminedituserprofil(cls,ip:str,user:UserEditProfileAdmin):
        en_user_id = user.user_id
        user_id = UserID().decode(en_user_id)
        result:list[str] = []
        if CheckUserIdExists(user_id=user_id,ip=ip):
            if user.username is not None:
                result.append(ModifyUserUsername(ip=ip,user_id=user_id,username=user.username))
            if user.email is not None:
                result.append(ModifyUserEmail(ip=ip,user_id=user_id,email=user.email))
            if user.full_name is not None:
                result.append(ModifyUserFullName(ip=ip,user_id=user_id,full_name=user.full_name))
            if user.is_2fa_enable is not None:
                result.append(ModifyUserIs2faEnable(ip=ip,user_id=user_id,is_2fa_enable=user.is_2fa_enable))
            if user.totp_type is not None:
                result.append(ModifyUserTotpType(ip=ip,user_id=user_id,totp_type=user.totp_type))
            if user.telegram_id is not None:
                result.append(ModifyUserTelegramID(ip=ip,user_id=user_id,telegram_id=user.telegram_id))
            if user.password is not None:
                password_policy_result = cls._password_policy(user.password)
                if password_policy_result == True:
                    result.append(ModifyUserPassword(ip=ip,user_id=user_id,password=passwordmanger.Hasher(user.password)))
                else:
                    logger.warning(
                        ip=ip,
                        e=f"(USER_ID:{user_id}) A jelszó nem felel meg a jelszó szabályzatnak: {password_policy_result}",
                    )
                    result.append("A jelszó nem felel meg a jelszó szabályzatnak.")

            if user.is_active is not None:
                result.append(ModifyUserIsActive(ip=ip,user_id=user_id,is_active=user.is_active))
            if user.email_verified is not None:
                result.append(ModifyUserEmailVerified(ip=ip,user_id=user_id,email_verified=user.email_verified))
            if user.role_id is not None:
                en_role_id = user.role_id
                role_id = RoleID().decode(en_role_id)
                if CheckRoleExits(ip=ip,role_id=role_id):
                    result.append(ModifyUserRoleID(ip=ip,user_id=user_id,role_id=role_id))
                else:
                    result.append(f"A megadott szerepkör nem létezik.")
            return result
        else:
            raise UserNotFoundError(ip=ip,message=f"")
    
    @classmethod
    def _password_policy(cls,password:str) -> bool|list[str]:
        password_result = PasswordPolicy(password)
        if  password_result== []:
            return True
        else:
            return password_result


    @classmethod
    def getadminedituserprofil(cls,ip:str,user:GetUserEditProfilAdmin):
        