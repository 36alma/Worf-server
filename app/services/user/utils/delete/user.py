from services.audit import writer as audit
from services.audit.actions import AuditAction
from uuid import UUID
from typing import Literal
from db.session import SessionLocal
from models import user_model
from models.vote.vote import Vote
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
                        # A szavazatok megmaradnak, csak jelöljük, hogy a szavazó törölve lett.
                        Session.query(Vote).filter(Vote.user_id == user_id).update(
                            {Vote.isuserdeleted: True}, synchronize_session=False)
                        # törlés előtt: az audit azonosító a sorral együtt tűnik el
                        audit.record(Session, AuditAction.USER_DELETED, target=user_id)
                        Session.delete(db_user)
                        logger.info(ip, {"event": "UserDeleted", "user_id": str(user_id)}, "Felhasználó törölve.")
                        return True
                    else:
                        raise RecordNotFoundError(
                            ip=ip, message="Felhasználó nem található.", extra={"user_id": str(user_id)})
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message="Váratlan adatbázishiba a felhasználó törlésekor.",
                extra={"error_type": type(exc).__name__, "user_id": str(user_id), "error_message": str(exc)})
