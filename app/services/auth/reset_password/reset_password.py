from services.audit import writer as audit
from services.audit.actions import AuditAction
from db.session import SessionLocal
from core import passwordmanger, AuthenticationError, UserNotFoundError, logger, config
from models import forget_password_tokens_model, user_model
from schemas.IN import UserResetPassword
from core.logger import redact
from services.auth.auth_utils import SHACreate
from services.auth.auth_utils import PasswordPolicy
from services.auth.reset_password.utils.checktoken import ResetPasswordTokenCheck
from services.auth.token.session_revocation import revoke_user_sessions
from services.security import protection
from services.notifiers import Notifiers
from conf.notifiers.structures.auth.reset_password import ResetPassword as ResetPasswordNotifier
import asyncio
from uuid import UUID


class Auth_Reset_Password_Class():
    """
    Jelszó visszaállítás osztály.
    Paraméterek:
        ip: A kérés IP címe.
        user: A felhasználó adatai.
        reset_token: A jelszó visszaállító token.
    Visszatérési érték:
        A jelszó visszaállítás eredménye.

    Kivételek:
        AuthenticationError: Ha a jelszó visszaállító token érvénytelen.
        AuthenticationError: Ha a jelszó visszaállító token lejárt.
        AuthenticationError: Ha a jelszó visszaállító token visszavonásra került.
        AuthenticationError: Ha a jelszó visszaállító token érvénytelen visszavonási állapot.
        AuthenticationError: Ha a jelszó visszaállító token érvénytelen lejárati állapot.
        AuthenticationError: Ha a jelszó visszaállító token érvénytelen visszavonási állapot.
    Példa:
        reset_password = Auth_Reset_Password_Class(ip="127.0.0.1",user=UserResetPassword,reset_token="1234567890")()
        if reset_password:
            return {"message": "Jelszó visszaállítva."}
    """

    def __init__(self, ip: str, user: UserResetPassword, reset_token: str):
        self.ip = ip
        self.user = user
        self.raw_reset_token = reset_token
        self.reset_token = SHACreate(reset_token)

    def __call__(self):
        self.user_id = ResetPasswordTokenCheck(
            self.ip, reset_token=self.reset_token, return_user_id=True)
        if isinstance(self.user_id, UUID):
            if self.__check_new_password():
                password_policy = self.__password_policy()
                if password_policy:
                    self.__generate_new_password()
                    if self.__update_user_password():
                        if self.__update_forget_password_token():
                            revoke_user_sessions(self.ip, self.user_id)
                            self.__send_reset_password_notification()
                            return {"message": "Jelszó visszaállítva."}
                else:
                    return {"message": "A megadott jelszó nem felel meg a jelszópolitikának.",
                            "errors": password_policy, "status_code": 400}

    def __check_new_password(self):
        if self.user.newpassword == self.user.newpassword_rep:
            return True
        else:
            raise AuthenticationError(ip=self.ip, extra={}, message="Az új jelszavak nem egyeznek.")

    def __generate_new_password(self):
        try:
            self.hashed_new_password = str(passwordmanger.Hasher(self.user.newpassword))
        except Exception as e:
            raise AuthenticationError(
                ip=self.ip, extra={"error_type": type(e).__name__, "user_id": str(self.user_id), "error_message": str(e)},
                message="Ismeretlen hiba történt az új jelszó generálása során.")

    def __update_user_password(self):
        with SessionLocal() as session:
            db_user = session.query(
                user_model.User).filter(
                user_model.User.id == self.user_id).first()
            if db_user:
                db_user.password = self.hashed_new_password
                email = db_user.email
                # Az e-mailes linken érkező új jelszó a tulajdonos megerősítése.
                db_user.owner_confirmation_required_at = None
                audit.record_defensive(session, AuditAction.AUTH_PASSWORD_RESET,
                                       actor=self.user_id, target=self.user_id)
                session.commit()
                # az automatikus zárolás feloldódik, az admin által tett nem
                protection.reset(email)
                return True
            else:
                raise UserNotFoundError(
                    ip=self.ip, extra={"user_id": str(self.user_id)},
                    message="A felhasználó nem található a jelszó visszaállítása során.")

    def __update_forget_password_token(self):
        with SessionLocal() as session:
            db_password_reset_token = session.query(forget_password_tokens_model.ForgetPasswordToken).filter(
                forget_password_tokens_model.ForgetPasswordToken.token == self.reset_token).first()
            if db_password_reset_token:
                db_password_reset_token.used = True
                session.commit()
                logger.auth(self.ip, {"user_id": str(self.user_id)}, "Jelszó visszaállítva.")
                return True
            else:
                raise AuthenticationError(
                    ip=self.ip, extra={"token": redact(self.reset_token)},
                    message="Hiba történt a jelszó visszaállító token frissítése során.")  # SECURITY FIX: VULN-005

    def __send_reset_password_notification(self) -> None:
        if config.MAIL_ENABLED is not True:
            return
        try:
            with SessionLocal() as session:
                db_user = session.query(user_model.User).filter(
                    user_model.User.id == self.user_id).first()
                if db_user is None:
                    return
                reset_notifier = ResetPasswordNotifier(
                    receiver_user_id=self.user_id,
                    token=self.raw_reset_token,
                    fullname=db_user.full_name,
                    email=db_user.email,
                )
                asyncio.run(Notifiers(ip=self.ip, types=["mail", "push"], message_obj=reset_notifier)())
        except Exception as e:
            logger.error(
                self.ip, {"error_type": type(e).__name__, "user_id": str(self.user_id), "error_message": str(e)},
                "Reset password notification send failed.")

    def __password_policy(self) -> bool | list[str]:
        if PasswordPolicy(self.user.newpassword) == []:
            return True
        else:
            return PasswordPolicy(self.user.newpassword)
