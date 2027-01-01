from services.audit import writer as audit
from services.audit.actions import AuditAction
from uuid import UUID

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core import (
    AuthenticationError,
    DatabaseError,
    DatabaseRecordError,
    passwordmanger,
)
from db.session import SessionLocal
from models import user_model
from services.auth.auth_utils import PasswordPolicy
from utils.emailcheck import Emailcheck
from utils.fullnamecheck import Fullnamecheck
from utils.usernamecreate import UserNameCreate
from core.logger import pii


class CreateUser:
    """
    Felhasznalo letrehozasa admin oldalrol.

    A register service alap validacioit es rekord letrehozasat hasznositja
    ujra, de email verification token generalas nelkul.
    """

    def __new__(  # type: ignore[misc]
        cls,
        ip: str,
        fullname: str,
        email: str,
        password: str,
        role_id: UUID | None = None,
        is_active: bool = True,
        email_verified: bool = False,
    ) -> dict[str, str | bool]:
        fullname_valid = Fullnamecheck(fullname)
        email_valid = Emailcheck(email)
        password_policy = cls._password_policy(password)
        email_unique = cls._email_unique(ip=ip, email=email)

        if password_policy is not True:
            raise AuthenticationError(
                ip=ip,
                message="A megadott jelszo nem felel meg a jelszo szabalyozatnak.",
                extra={"email": pii(email), "password_policy": str(password_policy)},
            )

        if not fullname_valid:
            raise AuthenticationError(
                ip=ip,
                message="A megadott teljes nev nem ervenyes.",
                extra={"fullname": pii(fullname)},
            )

        if not email_valid:
            raise AuthenticationError(
                ip=ip,
                message="A megadott email cim nem ervenyes.",
                extra={"email": pii(email)},
            )

        if not email_unique:
            raise AuthenticationError(
                ip=ip,
                message="A megadott email cim mar hasznalatban van.",
                extra={"email": pii(email)},
            )

        return cls._record_user(
            ip=ip,
            fullname=fullname,
            email=email,
            password=password,
            role_id=role_id,
            is_active=is_active,
            email_verified=email_verified,
        )

    @staticmethod
    def _password_policy(password: str) -> bool | list[str]:
        result = PasswordPolicy(password)
        if result == []:
            return True
        return result

    @staticmethod
    def _email_unique(ip: str, email: str) -> bool:
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_user = (
                        Session.query(user_model.User)
                        .filter(user_model.User.email == email)
                        .first()
                    )
                    return db_user is None
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message="Varatlan adatbazishiba az email egyediseg ellenorzese kozben.",
                    extra={"error_type": type(exc).__name__, "email": pii(email), "error_message": str(exc)},
                )

    @staticmethod
    def _record_user(
        ip: str,
        fullname: str,
        email: str,
        password: str,
        role_id: UUID | None,
        is_active: bool,
        email_verified: bool,
    ) -> dict[str, str | bool]:
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    new_user = user_model.User(
                        full_name=fullname,
                        email=email,
                        username=UserNameCreate(fullname)(),
                        password=passwordmanger.Hasher(password),
                        role_id=role_id,
                        is_active=is_active,
                        email_verified=email_verified,
                    )
                    Session.add(new_user)
                    Session.flush()
                    audit.record(Session, AuditAction.USER_CREATED, target=new_user.id)
                return {
                    "message": "Felhasznalo letrehozva.",
                    "user_id": str(new_user.id),
                    "email_verified": new_user.email_verified,
                }
        except IntegrityError as exc:
            raise DatabaseRecordError(
                ip=ip,
                message="Integritasi hiba a felhasznalo letrehozasakor.",
                extra={"error_type": type(exc).__name__, "email": pii(email), "error_message": str(exc)},
            )
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip,
                message="Varatlan adatbazishiba a felhasznalo letrehozasakor.",
                extra={"error_type": type(exc).__name__, "email": pii(email), "error_message": str(exc)},
            )
