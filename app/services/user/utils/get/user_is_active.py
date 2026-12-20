from uuid import UUID
from models import user_model
from sqlalchemy.exc import SQLAlchemyError
from core import UserNotFoundError, DatabaseError
from db.session import SessionLocal


class GetUserIsActive():
    def __new__(cls, ip: str | bool, user_id: UUID):  # type: ignore[misc]
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_user = Session.query(
                        user_model.User).filter(
                        user_model.User.id == user_id).first()
                    if db_user:
                        return db_user.is_active
                    else:
                        raise UserNotFoundError(
                            ip=ip, message="A felhasznalo nem talalható.",
                            extra={"user_id": str(user_id)},
                        )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message="Váratlan adatbázishiba a felhasznaló aktiv állapotanak lekerdezese során",
                    extra={"error_type": type(exc).__name__, "user_id": str(user_id), "error_message": str(exc)},
                )
