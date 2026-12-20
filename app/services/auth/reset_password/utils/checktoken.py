from db.session import SessionLocal
from models import forget_password_tokens_model, user_model
from core import config, AuthenticationError, UserNotFoundError, InvalidTokenError
import datetime
from typing import Literal
from uuid import UUID


class ResetPasswordTokenCheck():
    # type: ignore[misc]
    def __new__(cls, ip: str, reset_token: str,
                return_user_id: bool = False) -> UUID | None | Literal[True]:
        db_user_token = cls.__check_token(ip=ip, reset_token=reset_token)
        if db_user_token is not None:  # pyright: ignore[reportUnnecessaryComparison]
            if cls.__check_token_expiry(ip=ip, db_user_token=db_user_token):
                user_id = cls.__get_user_id(ip=ip, db_user_token=db_user_token)
                if user_id is not None:
                    if return_user_id:
                        return user_id
                    else:
                        return True

    @classmethod
    def __check_token(cls, ip: str, reset_token: str):
        with SessionLocal() as session:
            db_user_token = session.query(forget_password_tokens_model.ForgetPasswordToken).filter(
                forget_password_tokens_model.ForgetPasswordToken.token == reset_token,
                ~forget_password_tokens_model.ForgetPasswordToken.used
            ).first()
        if db_user_token:
            return db_user_token
        else:
            raise InvalidTokenError(ip=ip, extra={}, message="Érvénytelen jelszó visszaállító token.")

    @classmethod
    def __check_token_expiry(
            cls, ip: str, db_user_token: forget_password_tokens_model.ForgetPasswordToken):
        if datetime.datetime.now(config.Timezone_OBJ) < db_user_token.expires_at:
            return True
        else:
            raise AuthenticationError(ip=ip, extra={}, message="A jelszó visszaállító token lejárt.")

    @classmethod
    def __get_user_id(cls, ip: str,
                      db_user_token: forget_password_tokens_model.ForgetPasswordToken):
        with SessionLocal() as session:
            user = session.query(
                user_model.User).filter(
                user_model.User.id == db_user_token.user_id).first()
        if user:
            return user.id
        else:
            raise UserNotFoundError(
                ip=ip, extra={"user_id": str(db_user_token.user_id)},
                message="A felhasználó nem található a jelszó visszaállítása során.")
