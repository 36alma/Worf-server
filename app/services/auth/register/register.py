from services.audit import writer as audit
from services.audit.actions import AuditAction
from services.security import email_revert
from utils import Fullnamecheck, Emailcheck, UserNameCreate
from schemas.IN import User
from core import passwordmanger, logger, config
from db.session import SessionLocal
from models import email_verification_tokens_model, user_model
from services.notifiers import Notifiers
from conf.notifiers.structures.auth.already_registered import AlreadyRegisteredNotifier
from conf.notifiers.structures.auth.register import RegisterNotifier
from services.auth.auth_utils import PasswordPolicy
from fastapi import HTTPException
import base64
import secrets
import datetime
import hashlib
import asyncio
from typing import Any
from core.logger import pii


class Auth_Register_Class():
    """
    User registration service that validates input, enforces password policy, ensures email uniqueness, creates the user, and dispatches verification metadata.

    Example:
        >>> Auth_Register_Class(ip="127.0.0.1", user=User(fullname="Jane Doe", email="jane@example.com", password="S3cure!"))()
        {'message': 'Felhasználó regisztrálva.'}

    Raises:
        HTTPException: If full name is invalid, email format is invalid, password policy fails, or other registration validation errors occur (status_code=400).

    Returns:
        dict: Success or error payload; on success includes a confirmation message.
    """

    def __init__(self, ip: str, user: User):
        self.ip = ip
        self.user = user

    def __call__(self) -> dict[str, Any]:
        fullname_valid = Fullnamecheck(self.user.fullname)
        email_valid = Emailcheck(self.user.email)
        password_policy = self.__password_policy()
        email_unique = self.__email_unique()
        if password_policy:
            if email_unique:
                if fullname_valid and email_valid:
                    self.__record_user()
                    self.__send_register_notification()
                    logger.auth(self.ip, {"user_id": str(self.new_user_id)}, "Felhasználó regisztrálva.")
                    return {"message": "Felhasználó regisztrálva."}
                elif not fullname_valid:
                    logger.auth(self.ip, {"fullname": pii(self.user.fullname)}, "A megadott teljes név nem érvényes.")
                    raise HTTPException(
                        status_code=400,
                        detail="A megadott teljes név nem érvényes. Kérjük, legalább két nevet adjon meg, amely csak betűket, szóközöket, kötőjeleket vagy apostrofokat tartalmaz.")
                elif not email_valid:
                    logger.auth(self.ip, {"email": pii(self.user.email)}, "A megadott email cím nem érvényes.")
                    raise HTTPException(
                        status_code=400,
                        detail="A megadott email cím nem érvényes.")
                else:
                    logger.auth(self.ip, {"fullname": pii(self.user.fullname), "email": pii(self.user.email)}, "Ismeretlen hiba történt a regisztráció során.")
                    raise HTTPException(
                        status_code=400,
                        detail="Ismeretlen hiba történt a regisztráció során.")
            else:
                logger.auth(self.ip, {"email": pii(self.user.email)}, "A megadott email cím már használatban van.")
                self.__send_already_registered_message()  # SECURITY FIX: VULN-013
                # SECURITY FIX: VULN-013
                return {"message": "Ha a regisztráció feldolgozható, értesítést küldünk emailben."}
        else:
            logger.auth(self.ip, {"client_id": str(self.user.client_id)}, "A megadott jelszó nem felel meg a jelszópolitikának.")
            raise HTTPException(
                status_code=400,
                detail="A megadott jelszó nem felel meg a jelszópolitikának.")

    def __password_policy(self) -> bool | list[str]:
        result = PasswordPolicy(self.user.password)
        if result == []:
            return True
        else:
            return result

    def __record_user(self):
        with SessionLocal() as session:
            new_user = user_model.User(
                full_name=self.user.fullname,
                email=self.user.email,
                username=self.__create_username(),
                password=self.__hash_password(),
                email_verified=False,
            )

            session.add(new_user)
            session.flush()
            audit.record(session, AuditAction.AUTH_REGISTER, actor=new_user.id, target=new_user.id)
            session.commit()
            self.new_user_id = new_user.id
            self.email_verification_token = self.__generate_email_verification_token().encode()
            email_verification_token_expires_at = datetime.datetime.now(
                config.Timezone_OBJ) + datetime.timedelta(minutes=10)
            new_email_verification_token = email_verification_tokens_model.EmailVerificationTokens(
                user_id=self.new_user_id,
                token=hashlib.sha256(self.email_verification_token).hexdigest(),
                expires_at=email_verification_token_expires_at,
            )
            session.add(new_email_verification_token)
            session.commit()

    def __create_username(self):
        return UserNameCreate(self.user.fullname)()

    def __hash_password(self):
        return passwordmanger.Hasher(self.user.password)

    def __generate_email_verification_token(self):
        return base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip("=")

    def __email_unique(self) -> bool:
        with SessionLocal() as session:
            email_unique = session.query(user_model.User).filter(
                user_model.User.email == self.user.email).first()
            if email_unique:
                self.existing_user_id = email_unique.id  # SECURITY FIX: VULN-013
                self.existing_user_fullname = email_unique.full_name  # SECURITY FIX: VULN-013
                return False
            holder_id = email_revert.holder(session, self.user.email)
            if holder_id is not None:
                # a cím visszavonható csere alatt áll: a válasz ugyanaz, mint foglalt címnél
                holder = session.query(user_model.User).filter(user_model.User.id == holder_id).first()
                self.existing_user_id = holder_id
                self.existing_user_fullname = holder.full_name if holder else None
                return False
            return True

    def __send_register_notification(self) -> None:
        if config.MAIL_ENABLED is not True:
            return
        try:
            register_notifier = RegisterNotifier(
                receiver_user_id=self.new_user_id,
                fullname=self.user.fullname,
                email=self.user.email,
            )
            asyncio.run(Notifiers(ip=self.ip, types=["mail"], message_obj=register_notifier)())
        except Exception as e:
            logger.error(self.ip, {"error_type": type(e).__name__, "user_id": str(self.new_user_id), "error_message": str(e)},
                         "Register notification send failed.")

    def __send_already_registered_message(self) -> None:
        if config.MAIL_ENABLED is not True:
            return
        try:
            already_registered = AlreadyRegisteredNotifier(
                receiver_user_id=self.existing_user_id,
                fullname=self.existing_user_fullname or "",
            )
            notifiers = Notifiers(ip=self.ip, types=["mail"], message_obj=already_registered)
            asyncio.run(notifiers())
        except Exception as e:
            logger.error(self.ip, {"error_type": type(e).__name__, "existing_user_id": str(getattr(self, 'existing_user_id', None)), "error_message": str(e)},
                         "Already registered email send failed.")  # SECURITY FIX: VULN-013
