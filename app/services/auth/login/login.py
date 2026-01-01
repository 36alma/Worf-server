import uuid6
from core import AuthenticationError,UserNotFoundError,InvalidCredentialsError,passwordmanger
from schemas.IN import UserLogin
from models import user_model, twofa_model
from db.session import SessionLocal 
from utils import emailcheck,passwordcheck
from models.user_model import Totp_Type
from services.auth.login.login_handel import LoginHandel
from services.auth.auth_utils import SHACreate
from fastapi.responses import RedirectResponse
from urllib.parse import urlencode
class Auth_Login_Class():
    """
    Bejelentkezési folyamat kezelése:
    - email érvényesítése és felhasználó lekérdezése
    - jelszó ellenőrzése
    - 2FA/TOTP szükségességének megállapítása
    - tokenek és értesítések létrehozása LoginHandel segítségével
    """
    def __init__(self,ip:str,user:UserLogin) -> None:
        self.ip = ip
        self.user = user
    def __call__(self):    
        """
        Fő futtatás: validációk sorozata, majd siker esetén token generálás.
        """
        if self.__email_valid():
            if self.__user_valid():
                if self.__password_valid():
                    if self.__multimulti_factor_check():
                        if self.__totp_is_enabled():
                            raw_token = self.__multifactor_authentication_query_token_generate()
                            return RedirectResponse(url=f"/v1/oauth/multi-factor-authentication?{urlencode({"multi_factor_token":raw_token})}",status_code=302)
                        else:
                            login_handel = LoginHandel(ip=self.ip,device_type=self.user.device_type,safe_device=self.user.safe_device,user_id=self.db_user.id,client_id=self.user.client_id,scope=self.user.scope,device_token=self.user.device_token)
                            return login_handel()
    
    def __email_valid(self):
        """
        Email formátum ellenőrzése; hiba esetén AuthenticationError.
        """
        email_check = emailcheck.Emailcheck(self.user.email)
        if email_check == True:
            return True
        else:
            raise AuthenticationError(ip=self.ip,message=f"(CLIENT_ID:{self.user.client_id}) A megadott email cím nem érvényes.")
   
    def __user_valid(self):
        """
        Felhasználó lekérése email alapján; hiba, ha nem található.
        """
        with SessionLocal() as Session:
            db_user = Session.query(user_model.User).filter(user_model.User.email == self.user.email).first()
            if db_user:
                self.db_user = db_user
                return True
            else:
                raise UserNotFoundError(ip=self.ip,message=f"(USER_EMAIL:{self.user.email}) A megadott email címhez nem található felhasználó.")

    def __password_valid(self):
        """
        Jelszó ellenőrzése a tárolt hash-sel; hiba, ha nem egyezik.
        """
        password = passwordcheck.PasswordCheck(ip=self.ip,id=self.db_user.id,passwordhash=passwordmanger.Hasher(self.user.password))
        if password == True:
            return True
        else:
            raise InvalidCredentialsError(ip=self.ip,message=f"(USER_ID:{self.db_user.id}) Érvénytelen jelszó.")

    def __multimulti_factor_check(self):
        """
        Megállapítja, hogy a felhasználónál engedélyezett-e a 2FA.
        """
        if self.db_user.is_2fa_enable == True:
            return True
        else:
            return False
        
    def __totp_is_enabled(self):
        """
        Ellenőrzi, hogy a 2FA TOTP-alapú-e (ha engedélyezve van).
        """
        if self.db_user.totp_type == Totp_Type.TOTP:
            return True
        else:
            return False

    def __multifactor_authentication_query_token_generate(self) -> str:
        with SessionLocal() as Session:
            token = SHACreate()
            new_mfa_token = twofa_model.TwoFA(user_id=self.db_user.id,token=SHACreate(text=token))
            Session.add(new_mfa_token)
            Session.commit()
            return token