from core import AuthenticationError, UserNotFoundError, InvalidCredentialsError, passwordmanger
from schemas.IN import UserLogin
from models import user_model, twofa_tokens_model
from db.session import SessionLocal
from utils import emailcheck, passwordcheck
from models.user.user_model import Totp_Type
from services.auth.login.login_handel import LoginHandel
from services.auth.auth_utils import SHACreate
from fastapi.responses import RedirectResponse
from urllib.parse import urlencode
DUMMY_HASH = passwordmanger.Hasher("dummy_timing_equalizer_x9f2")  # SECURITY FIX: VULN-013


class Auth_Login_Class():
    """
    Bejelentkezési folyamat kezelése:
    - email érvényesítése és felhasználó lekérdezése
    - jelszó ellenőrzése
    - 2FA/TOTP szükségességének megállapítása
    - tokenek és értesítések létrehozása LoginHandel segítségével
    """

    def __init__(self, ip: str, user: UserLogin) -> None:
        self.ip = ip
        self.user = user

    def __call__(self):
        if self.__email_valid() and self.__user_valid() and self.__password_valid():
            assert self.db_user is not None
            if self.__multimulti_factor_check() and self.__totp_is_enabled():
                raw_token = self.__multifactor_authentication_query_token_generate()
                return RedirectResponse(
                    url=f"/v1/oauth/multi-factor-authentication?{urlencode({'multi_factor_token': raw_token})}", status_code=303)

            # 2FA not enabled or not TOTP -> proceed with standard login flow.
            login_handel = LoginHandel(
                ip=self.ip,
                device_type=self.user.device_type,
                safe_device=self.user.safe_device,
                user_id=self.db_user.id,
                client_id=self.user.client_id,
                client_secret=self.user.client_secret,
                device_token=self.user.device_token)
            return login_handel()

    def __email_valid(self):
        """
        Email formátum ellenőrzése; hiba esetén AuthenticationError.
        """
        email_check = emailcheck.Emailcheck(self.user.email)
        if email_check == True:
            return True
        else:
            raise AuthenticationError(
                ip=self.ip, message=f"(CLIENT_ID:{
                    self.user.client_id}) A megadott email cím nem érvényes.")

    def __user_valid(self):
        """
        Felhasználó lekérése email alapján; hiba, ha nem található.
        """
        with SessionLocal() as Session:
            db_user = Session.query(user_model.User).filter(
                user_model.User.email == self.user.email).first()
            if db_user:
                self.db_user = db_user
                return True
            else:
                self.db_user = None
                return True  # SECURITY FIX: VULN-013

    def __password_valid(self):
        """
        Jelszó ellenőrzése a tárolt hash-sel; hiba, ha nem egyezik.
        """
        hash_to_check = self.db_user.password if self.db_user is not None else DUMMY_HASH  # SECURITY FIX: VULN-013
        password = passwordmanger.Check(
            db_passsword=hash_to_check,
            user_password=self.user.password)
        if password == True and self.db_user is not None and self.db_user.is_active == True:
            return True
        else:
            raise InvalidCredentialsError(
                ip=self.ip, message="Hibás email vagy jelszó.")  # SECURITY FIX: VULN-013

    def __multimulti_factor_check(self):
        if self.db_user is None:
            return False
        if self.db_user.is_2fa_enable == True:
            return True
        else:
            return False

    def __totp_is_enabled(self):
        if self.db_user is None:
            return False
        if self.db_user.totp_type == Totp_Type.TOTP:
            return True
        else:
            return False

    def __multifactor_authentication_query_token_generate(self) -> str:
        assert self.db_user is not None
        with SessionLocal() as Session:
            token = SHACreate()
            new_mfa_token = twofa_tokens_model.TwofaTokens(
                user_id=self.db_user.id, token=SHACreate(text=token))
            Session.add(new_mfa_token)
            Session.commit()
            return token
