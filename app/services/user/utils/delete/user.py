from uuid import UUID
from typing import Literal
from db.session import SessionLocal
from models import user_model
from core import RecordNotFoundError, logger, DatabaseError
from sqlalchemy.exc import SQLAlchemyError


class DeleteUser():
    def __new__(cls, ip: str, user_id: UUID) -> Literal[True] | None:  # type: ignore[misc]
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    db_user = Session.query(
                        user_model.User).filter(
                        user_model.User.id == user_id).first()
                    if db_user:
                        Session.delete(db_user)
                        logger.info(ip=ip, e=f"(USER_ID:{user_id}) Felhasználó törölve.")
                        return True
                    else:
                        raise RecordNotFoundError(
                            ip=ip, message=f"(USER_ID:{user_id}) Felhasználó nem található.")
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message=f"(USER_ID:{user_id}) Váratlan adatbázishiba a felhasználó törlésekor: {exc}")
