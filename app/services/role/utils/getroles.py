from core import DatabaseError
from db.session import SessionLocal
from models import role_model
from sqlalchemy.exc import SQLAlchemyError
from uuid import UUID
import datetime


class GetRoles():
    # type: ignore[misc]
    def __new__(cls, ip: str) -> list[dict[str, str | UUID | None | datetime.datetime]]:
        result: list[dict[str, str | UUID | None | datetime.datetime]] = []
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_roles = Session.query(
                        role_model.Role).order_by(
                        role_model.Role.created_at.desc()).all()
                    if db_roles:
                        for db_role in db_roles:
                            result.append({"id": db_role.id,
                                           "name": db_role.name,
                                           "description": db_role.description,
                                           "modified_at": db_role.modified_at,
                                           "created_at": db_role.created_at})
                    return result
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip, extra={"error_type": type(exc).__name__, "error_message": str(exc)},
                    message="Váratlan adatbázishiba a szerepkörök lekérdezésekor.")
