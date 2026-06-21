from uuid import UUID
from db.session import SessionLocal
from models import role_model
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from core import DatabaseRecordError, DatabaseError, RecordNotFoundError, AppError, logger
from typing import Literal


class DeleteRole:
    """
    Szerepkör törlésére szolgáló segédosztály.
    Akkor használd, amikor egy meglévő szerepkört kell törölni az adatbázisból.
    Gondoskodik arról, hogy a tranzakciót biztonságosan kezelje, valamint az integritási hibákat
    (pl. duplikált név) jól értelmezhető kivételekké alakítsa.
    Visszaadja a törölt szerepkör azonosítóját.

    Args:
        ip (str|bool): A kérés indítójának IP címe, a hibalogok kiegészítéséhez.
        role_id (UUID, optional): A törlendő szerepkör azonosítója.
        role_name (str, optional): A törlendő szerepkör neve.

    Returns:
        Literal[True]: `True`, ha a szerepkör létezett és sikeresen törlődött.
        None: Ha van hiba a törlés során raise-olunk egy kivételt.

    Raises:
        RecordNotFoundError: Ha a megadott `role_id` vagy `role_name` nem létezik.
        DatabaseRecordError: Integritási hiba esetén (pl. duplikált név).
        DatabaseError: Bármilyen egyéb, váratlan SQLAlchemy hiba esetén.

    Example 1:
    ```python
    from services.role.delete import DeleteRole
    result = DeleteRole(ip="127.0.0.1", role_id=UUID("12345678-1234-1234-1234-1234567890ab"))
    print(result)# Literal[True]/None
    ```
    Example 2:
    ```python
    from services.role.delete import DeleteRole
    result = DeleteRole(ip="127.0.0.1", role_name="admin")
    print(result)# Literal[True]/None
    ```
    """
    def __new__(cls, ip: str | bool, role_id: UUID | None = None, role_name: str | None = None) -> Literal[True] | None:  # type: ignore[misc]
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    if role_id is not None:
                        db_role = Session.query(
                            role_model.Role).filter(
                            role_model.Role.id == role_id).first()
                        if db_role:
                            Session.delete(db_role)
                            logger.info(
                                ip=ip, e=f"(ROLE_ID:{role_id}) Szerepkör törölve: {
                                    db_role.name} (ID:{
                                    db_role.id})")
                            return True
                        else:
                            raise RecordNotFoundError(
                                ip=ip, message=f"(ROLE_ID:{role_id}) Szerepkör nem található.")
                    elif role_name is not None:
                        db_role = Session.query(
                            role_model.Role).filter(
                            role_model.Role.name == role_name).first()
                        if db_role:
                            Session.delete(db_role)
                            logger.info(
                                ip=ip, e=f"(ROLE_NAME:{role_name}) Szerepkör törölve: {
                                    db_role.name} (ID:{
                                    db_role.id})")
                            return True
                        else:
                            raise RecordNotFoundError(
                                ip=ip, message=f"(ROLE_NAME:{role_name}) Szerepkör nem található.")
                    else:
                        raise AppError(
                            ip=ip, message="Szerepkör törlésekor vagy a role_id vagy a role_name paramétert kell megadni.")
            except IntegrityError as exc:
                raise DatabaseRecordError(
                    ip=ip, message=f"Sikertelen szerepkör törlés: integritási szabály sérül. {exc}")
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip, message=f"Váratlan adatbázishiba a szerepkör törlésekor: {exc}")
