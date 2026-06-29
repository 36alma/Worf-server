from uuid import UUID
from db.session import SessionLocal
from models import role_permission_model, role_model, permission_model
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from core import DatabaseRecordError, DatabaseError, logger, AppError, RecordNotFoundError
from typing import Literal


class RoleLink:
    """
    Szerepkör és jogosultság összekapcsolását végző segédosztály.
    Akkor használd, amikor egy szerepkörhez egy jogosultságot kell hozzárendelni.
    Gondoskodik arról, hogy a tranzakciót biztonságosan kezelje, valamint az integritási hibákat
    (pl. duplikált név) jól értelmezhető kivételekké alakítsa.
    Visszaadja a kapcsolódás sikerességét.

    Args:
        ip (str|bool): A kérés indítójának IP címe, a hibalogok kiegészítéséhez.
        role_id (UUID, optional): A szerepkör azonosítója.
        role_name (str, optional): A szerepkör neve.
        permission_id (UUID, optional): A jogosultság azonosítója.
        permission_name (str, optional): A jogosultság neve.

    Returns:
        Literal[True]: `True`, ha a szerepkör és a jogosultság sikeresen összekapcsolódott.
        None: Ha van hiba a kapcsolódás során raise-olunk egy kivételt.

    Raises:
        DatabaseRecordError: Integritási hiba esetén (pl. duplikált név).
        DatabaseError: Bármilyen egyéb, váratlan SQLAlchemy hiba esetén.

    Example:
    ```python
    from services.role.link import RoleLink
    result = RoleLink(ip="127.0.0.1", role_id=UUID("12345678-1234-1234-1234-1234567890ab"), permission_id=UUID("12345678-1234-1234-1234-1234567890ab"))
    print(result)# Literal[True]/None
    ```
    """
    def __new__(cls, ip: str | bool, role_id: UUID | None = None, role_name: str | None = None, permission_id: UUID | None = None, permission_name: str | None = None) -> Literal[True] | None:  # type: ignore[misc]
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    if role_name is not None and permission_name is not None and role_id is None and permission_id is None:
                        db_role = Session.query(
                            role_model.Role).filter(
                            role_model.Role.name == role_name).first()
                        if db_role:
                            db_permission = Session.query(permission_model.Permission).filter(
                                permission_model.Permission.name == permission_name).first()
                            if db_permission:
                                new_role_permission = role_permission_model.RolePermission(
                                    role_id=db_role.id, permission_id=db_permission.id)
                                Session.add(new_role_permission)
                                Session.commit()
                                logger.info(
                                    ip=ip,
                                    e=f"(ROLE_NAME:{role_name}) Összekapcsolva a jogosultsággal (PERMISSION_NAME:{permission_name})")
                                return True
                            else:
                                raise RecordNotFoundError(
                                    ip=ip, message=f"(PERMISSION_NAME:{permission_name}) Jogosultság nem található.")
                        else:
                            raise RecordNotFoundError(
                                ip=ip, message=f"(ROLE_NAME:{role_name}) Szerepkör nem található.")
                    elif role_id is not None and permission_id is not None and role_name is None and permission_name is None:
                        db_role = Session.query(
                            role_model.Role).filter(
                            role_model.Role.id == role_id).first()
                        if db_role:
                            db_permission = Session.query(
                                permission_model.Permission).filter(
                                permission_model.Permission.id == permission_id).first()
                            if db_permission:
                                new_role_permission = role_permission_model.RolePermission(
                                    role_id=db_role.id, permission_id=db_permission.id)
                                Session.add(new_role_permission)
                                Session.commit()
                                logger.info(
                                    ip=ip, e=f"(ROLE_ID:{role_id}) Összekapcsolva a jogosultsággal (PERMISSION_ID:{permission_id})")
                                return True
                            else:
                                raise RecordNotFoundError(
                                    ip=ip, message=f"(PERMISSION_ID:{permission_id}) Jogosultság nem található.")
                        else:
                            raise RecordNotFoundError(
                                ip=ip, message=f"(ROLE_ID:{role_id}) Szerepkör nem található.")
                    else:
                        raise AppError(
                            ip=ip,
                            message="Szerepkör és jogosultság összekapcsolásához vagy a role_id vagy a role_name és permission_id vagy permission_name paramétert kell megadni.")
            except IntegrityError as exc:
                raise DatabaseRecordError(
                    ip=ip,
                    message=f"Sikertelen szerepkör és jogosultság összekapcsolás: integritási szabály sérül. {exc}")
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip, message=f"Váratlan adatbázishiba a szerepkör és jogosultság összekapcsolásakor: {exc}")
