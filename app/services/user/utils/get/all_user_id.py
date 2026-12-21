from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, RecordNotFoundError
from db.session import SessionLocal
from models import user_model


class GetAllUserID:
    """
    Az összes felhasználó azonosítóját kérdezi le az adatbázisból.

    Meghívás:
    ```python
    from services.user.utils.get.all_user_id import GetAllUserID

    user_ids = GetAllUserID(ip="127.0.0.1",limit=20)
    ```

    Visszatérési érték:
    - `list[UUID]`: a rendszerben található felhasználók azonosítói.

    Kivétel (`raise`):
    - `RecordNotFoundError`: ha nincs egyetlen felhasználó sem.
    - `DatabaseError`: ha lekérdezés közben adatbázis hiba történik.
    """
    def __new__(cls, ip: str, limit: int) -> list[UUID]:  # type: ignore[misc]
        result: list[UUID] = []
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_users = Session.query(user_model.User).order_by(
                        user_model.User.created_at.desc()).limit(limit).all()
                    if db_users:
                        for user in db_users:
                            result.append(user.id)
                        return result
                    else:
                        raise RecordNotFoundError(
                            ip=ip,
                            message="Nem található egyetlen felhasználó sem a lekérdezéshez.",
                            extra={},
                        )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message="Váratlan adatbázishiba történt a felhasználó azonosítók lekérdezése során",
                    extra={"error_type": type(exc).__name__, "error_message": str(exc)},
                )
