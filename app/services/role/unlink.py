from uuid import UUID
from db.session import SessionLocal
from models import role_permission_model, role_model, permission_model
from core import RecordNotFoundError, DatabaseRecordError, DatabaseError, logger, AppError
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from typing import Literal


class UnLinkRolePermission:
    """
    Szerepkör és jogosultság kapcsolat törlésére szolgáló segédosztály.


    Args:
        ip (str|bool): A kérés indítójának IP címe, a hibalogok kiegészítéséhez.
        role_id (UUID, optional): A törlendő szerepkör azonosítója.
        role_name (str, optional): A törlendő szerepkör neve.
        permission_id (UUID, optional): A törlendő jogosultság azonosítója.
        permission_name (str, optional): A törlendő jogosultság neve.


    Example 1:
    ```python
    from services.role.unlink import UnLinkRolePermission
    result = UnLinkRolePermission(ip="127.0.0.1", role_id=UUID("12345678-1234-1234-1234-1234567890ab"), permission_id=UUID("12345678-1234-1234-1234-1234567890ab"))
    print(result)# Literal[True]/None
    ```

    Example 2:
    ```python
    from services.role.unlink import UnLinkRolePermission
    result = UnLinkRolePermission(ip="127.0.0.1", role_name="admin", permission_name="user.list")
    print(result)# Literal[True]/None
    ```

    Visszatérési érték:
        True sikeres törlés esetén; más esetben kivételt dob.
        None ha nem sikerult a törlés és raise-olunk egy kivételt.

    Felmerülő kivétel(ek):
        RecordNotFoundError: ha a szerepkör vagy jogosultság vagy a kapcsolat nem található.
        AppError: ha a kötelező paraméterek egyike sincs megadva (id-k vagy nevek).
        DatabaseRecordError: integritási hiba miatt nem törölhető a kapcsolat.
        DatabaseError: váratlan SQLAlchemy hiba a művelet során.
    """
    def __new__(cls, ip: str | bool, role_id: UUID | None = None, role_name: str | None = None, permission_id: UUID | None = None, permission_name: str | None = None) -> Literal[True] | None:  # type: ignore[misc]
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    if role_id is not None and permission_id is not None:
                        db_role = Session.query(
                            role_model.Role).filter(
                            role_model.Role.id == role_id).first()
                        if db_role:
                            db_permission = Session.query(
                                permission_model.Permission).filter(
                                permission_model.Permission.id == permission_id).first()
                            if db_permission:
                                db_role_permission = Session.query(role_permission_model.RolePermission).filter(
                                    role_permission_model.RolePermission.role_id == db_role.id and role_permission_model.RolePermission.permission_id == db_permission.id).first()
                                if db_role_permission:
                                    Session.delete(db_role_permission)
                                    Session.commit()
                                    logger.info(
                                        ip=ip, e=f"(ROLE_ID:{role_id}) Szerepkör és jogosultság leválasztva (PERMISSION_ID:{permission_id})")
                                    return True
                                else:
                                    raise RecordNotFoundError(
                                        ip=ip, message=f"(ROLE_ID:{role_id}) Szerepkör és jogosultság nem található.")
                            else:
                                raise RecordNotFoundError(
                                    ip=ip, message=f"(PERMISSION_ID:{permission_id}) Jogosultság nem található.")
                        else:
                            raise RecordNotFoundError(
                                ip=ip, message=f"(ROLE_ID:{role_id}) Szerepkör nem található.")
                    elif role_id is not None and permission_id is None and role_name is not None and permission_name is not None:
                        db_role = Session.query(
                            role_model.Role).filter(
                            role_model.Role.name == role_name).first()
                        if db_role:
                            db_permission = Session.query(permission_model.Permission).filter(
                                permission_model.Permission.name == permission_name).first()
                            if db_permission:
                                db_role_permission = Session.query(role_permission_model.RolePermission).filter(
                                    role_permission_model.RolePermission.role_id == db_role.id and role_permission_model.RolePermission.permission_id == db_permission.id).first()
                                if db_role_permission:
                                    Session.delete(db_role_permission)
                                    Session.commit()
                                    logger.info(
                                        ip=ip,
                                        e=f"(ROLE_NAME:{role_name}) Szerepkör és jogosultság leválasztva (PERMISSION_NAME:{permission_name})")
                                    return True
                                else:
                                    raise RecordNotFoundError(
                                        ip=ip, message=f"(ROLE_NAME:{role_name}) Szerepkör és jogosultság nem található.")
                            else:
                                raise RecordNotFoundError(
                                    ip=ip, message=f"(PERMISSION_NAME:{permission_name}) Jogosultság nem található.")
                        else:
                            raise RecordNotFoundError(
                                ip=ip, message=f"(ROLE_NAME:{role_name}) Szerepkör nem található.")
                    else:
                        raise AppError(
                            ip=ip,
                            message="Szerepkör és jogosultság leválasztásához vagy a role_id és permission_id paramétert vagy a role_name és permission_name paramétert kell megadni.")
            except IntegrityError as exc:
                raise DatabaseRecordError(
                    ip=ip, message=f"Sikertelen szerepkör és jogosultság leválasztás: integritási szabály sérül. {exc}")
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip, message=f"Váratlan adatbázishiba a szerepkör és jogosultság leválasztásakor: {exc}")
