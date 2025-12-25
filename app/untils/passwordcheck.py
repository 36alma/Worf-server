from models import user_model
from core import passwordmanger, UserNotFoundError,AuthenticationError, UserIsInactive
from db.session import SessionLocal
class PasswordCheck:
    def __new__(cls,ip:str,id:str,passwordhash:str):
        with SessionLocal() as session:
            db_hash = session.query(user_model.User).filter(user_model.User.id == id).first()
        if db_hash:
            if db_hash.is_active == True:
                return passwordmanger.Check(db_passsword=db_hash.password,user_password=passwordhash)
            else:
                raise UserIsInactive(ip=ip,message=f"(USER_ID:{id}) A felhasználó inaktív a jelszó ellenőrzése során.")
        elif not db_hash:
            raise UserNotFoundError(ip=ip,message=f"(USER_ID:{id}) A felhasználó nem található a jelszó ellenőrzése során.")
        else: 
            raise AuthenticationError(ip=ip,message=f"(USER_ID:{id}) Ismeretlen hiba történt a jelszó ellenőrzése során.")