from uuid import UUID
from db.session import SessionLocal
from sqlalchemy.exc import SQLAlchemyError
from core import DatabaseError, RecordNotFoundError
from models import role_model


class GetRoleName:
    """
    Szerepkör nevének lekérdezése szerepkör azonosító alapján.

    Meghívás:
    ```python
    from services.role.utils.getrolename import GetRoleName

    role_name = GetRoleName(ip="127.0.0.1", role_id=role_id)
    ```

    Visszatérési érték:
    - `str`: a szerepkör neve, ha a rekord megtalálható.

    Kivétel (`raise`):
    - `RecordNotFoundError`: ha a megadott `role_id` nem található.
    - `DatabaseError`: ha lekérdezés közben adatbázis hiba történik.
    """

    def __new__(cls, ip: str, role_id: UUID) -> str | None:  # type: ignore[misc]
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_role = Session.query(
                        role_model.Role).filter(
                        role_model.Role.id == role_id).first()
                    if db_role:
                        return db_role.name
                    else:
                        raise RecordNotFoundError(
                            ip=ip,
                            extra={"role_id": str(role_id)},
                            message="A megadott szerepkör nem található.",
                        )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    extra={"error_type": type(exc).__name__, "role_id": str(role_id), "error_message": str(exc)},
                    message="Váratlan adatbázishiba a szerepkör lekérdezésekor.",
                )
