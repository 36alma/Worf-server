from uuid import UUID
from db.session import SessionLocal
from models import role_model
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from core import DatabaseRecordError, DatabaseError


class CreateRole:
    """
    Szerepkör létrehozását végző segédosztály.
    Akkor használd, amikor egy új szerepkört kell létrehozni az adatbázisban.
    Gondoskodik arról, hogy a tranzakciót biztonságosan kezelje, valamint az integritási hibákat
    (pl. duplikált név) jól értelmezhető kivételekké alakítsa.
    Visszaadja a létrehozott szerepkör azonosítóját.

    Args:
        ip (str|bool): A kérés indítójának IP címe, a hibalogok kiegészítéséhez.
        name (str): A szerepkör neve.
        description (str, optional): A szerepkör leírása.

    Example:
    ```python
    from services.role.create import CreateRole
    new_role_id = CreateRole(ip="127.0.0.1", name="admin", description="Administrator role")
    print(new_role_id)
    UUID("12345678-1234-1234-1234-1234567890ab")
    ```
    Returns:
        UUID: A létrehozott szerepkör azonosítója.

    Raises:
        DatabaseRecordError: Integritási hiba esetén (pl. duplikált név).
        DatabaseError: Bármilyen egyéb, váratlan SQLAlchemy hiba esetén.
    """

    # type: ignore[misc]
    def __new__(cls, ip: str | bool, name: str, description: str | None = None) -> UUID:
        with SessionLocal() as Session:
            try:
                new_role = role_model.Role(name=name, description=description)
                Session.add(new_role)
                Session.commit()
                return new_role.id
            except IntegrityError as exc:
                raise DatabaseRecordError(
                    ip=ip, extra={"error_type": type(exc).__name__, "error_message": str(exc)},
                    message="Sikertelen szerepkör létrehozás: integritási szabály sérül.")
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip, extra={"error_type": type(exc).__name__, "error_message": str(exc)},
                    message="Váratlan adatbázishiba a szerepkör létrehozásakor.")
