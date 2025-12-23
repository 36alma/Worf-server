from untils import fullnamecheck,emailcheck, usernamecreate
from schemas.IN import User
from core import passwordmanger, AuthenticationError
from db.session import SessionLocal
from models import user_model
from core import logger
class Auth_Register_Class():
    def __new__(cls,ip:str,user:User):
        fullname_valid = fullnamecheck.Fullnamecheck(user.fullname)
        email_valid = emailcheck.Emailcheck(user.email)
        if fullname_valid and email_valid:
            username = usernamecreate.UserNameCreate(user.fullname).username
            hashed_password = passwordmanger.Hasher(user.password)
            with SessionLocal() as session:
                new_user = user_model.User(
                    full_name=user.fullname,
                    email=user.email,
                    username=username,
                    password=hashed_password
                )
                session.add(new_user)
                session.commit()
                logger.auth(ip=ip,types="Register",e=f"(USER_ID:{new_user.id}) Felhasználó regisztrálva.")
                return {"message": "Felhasználó regisztrálva."}
        elif not fullname_valid:
            raise AuthenticationError(ip=ip,message=f"(FULLNAME:{user.fullname}) A megadott teljes név nem érvényes.")
        elif not email_valid:
            raise AuthenticationError(ip=ip,message=f"(EMAIL:{user.email}) A megadott email cím nem érvényes.")
        else:
            raise AuthenticationError(ip=ip,message=f"(FULLNAME:{user.fullname},EMAIL:{user.email}) Ismeretlen hiba történt a regisztráció során.")
