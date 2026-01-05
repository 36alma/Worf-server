from models import user_model
from db.session import SessionLocal
from core import RecordNotFoundError
class GetUserRoleID():
    def __new__(cls,ip:str,user_id:str,) -> str:
        with SessionLocal() as Session:
            db_user_role_id = Session.query(user_model.User.role_id).filter(user_model.User.id == user_id,user_model.User.is_active == True).first()
            if db_user_role_id:
                return db_user_role_id[0]
            else:
                raise RecordNotFoundError(ip=ip,message=f"(USER_ID:{user_id}) A megadott felhasználó nem található vagy inaktív.")
