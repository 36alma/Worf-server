from utils import Emailcheck
from models import user_model, forget_password_tokens_model
from core import passwordmanger, UserNotFoundError, AuthenticationError
from db.session import SessionLocal
from schemas.IN import UserForgetPassword
from core import logger
from conf.notifiers.structures.auth.forget_password import ForgetPasswordNotifier
from services.notifiers.Main.notifiers import Notifiers
import asyncio
from services.auth.auth_utils import SHACreate


class Auth_Forget_Password_Class():
    """
    Elfelejtett jelszó folyamatot kezelő szolgáltatás:
    - Email validálás
    - Visszaállító token generálás és mentés
    - Értesítő kiküldése e-mailben
    """

    def __init__(self, ip: str, user: UserForgetPassword):
        self.ip = ip
        self.user = user
        self.user_id = None

    def __call__(self):
        """
        Fő végrehajtás: email ellenőrzés, token rögzítés, értesítés küldése.
        """
        user_email_valid = Emailcheck(self.user.email)
        self.db_user_id = None  # SECURITY FIX: VULN-013
        if user_email_valid:
            with SessionLocal() as session:
                self.db_user = session.query(user_model.User).filter(
                    user_model.User.email == self.user.email).first()
                if self.db_user:
                    self.db_user_id = self.db_user.id
            if self.db_user_id:
                self.__record_forget_password_token()
                self.__send_forget_password_message()
                logger.auth(
                    ip=self.ip, types="ForgetPassword", e=f"(USER_ID:{
                        self.user_id}) Jelszó visszaállító email küldve.")
                # SECURITY FIX: VULN-013
                return {"message": "Ha a megadott email regisztrált, küldtünk egy levelet."}
            elif not self.db_user_id:
                logger.auth(
                    ip=self.ip,
                    types="ForgetPassword",
                    e="Jelszó visszaállítási kérés feldolgozva.")
                # SECURITY FIX: VULN-013
                return {"message": "Ha a megadott email regisztrált, küldtünk egy levelet."}
            else:
                raise AuthenticationError(
                    ip=self.ip, message=f"(USER_MAIL:{
                        self.user.email}) Ismeretlen hiba történt a felhasználó lekérdezése során.")
        elif not user_email_valid:
            raise AuthenticationError(
                ip=self.ip, message=f"(USER_MAIL:{
                    self.user.email}) A megadott email cím nem érvényes.")
        else:
            raise AuthenticationError(
                ip=self.ip, message=f"(USER_MAIL:{
                    self.user.email}) Ismeretlen hiba történt az email ellenőrzése során.")

    def __record_forget_password_token(self):
        """
        Token generálása és eltárolása, majd a token és user_id eltárolása az objektumban.
        """
        with SessionLocal() as session:
            token = passwordmanger.GenerateToken()
            new_token = forget_password_tokens_model.ForgetPasswordToken(
                user_id=self.db_user_id,
                token=SHACreate(token),
                expires_at=passwordmanger.TokenExpireTime(
                    minutes=30),
                used=False)
            session.add(new_token)
            session.commit()
            self.token = token
            self.user_id = new_token.user_id
            logger.auth(
                ip=self.ip, types="ForgetPassword", e=f"(USER_ID:{
                    self.db_user_id}) Jelszó visszaállító token létrehozva.")

    def __send_forget_password_message(self):
        if self.user_id is None:
            raise AuthenticationError(ip=self.ip, message="Felhasználó azonosító nem található.")
        forget_password = ForgetPasswordNotifier(receiver_user_id=self.user_id, token=self.token)
        notifiers = Notifiers(ip=self.ip, types=["mail"], message_obj=forget_password)
        asyncio.run(notifiers())
