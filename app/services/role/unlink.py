from services.audit import writer as audit
from services.audit.actions import AuditAction
from uuid import UUID

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core import AppError, DatabaseError, DatabaseRecordError, RecordNotFoundError, logger
from sqlalchemy.orm import Session
from db.session import SessionLocal
from models import permission_model, role_model, role_permission_model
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
                        db_role = Session.query(role_model.Role).filter(role_model.Role.id == role_id).first()
                        if db_role is None:
                            raise RecordNotFoundError(ip=ip, message="Szerepkör nem található.", extra={"role_id": str(role_id)})
                        db_permission = Session.query(permission_model.Permission).filter(permission_model.Permission.id == permission_id).first()
                        if db_permission is None:
                            raise RecordNotFoundError(ip=ip, message="Jogosultság nem található.", extra={"permission_id": str(permission_id)})
                        return cls._unlink(ip, Session, db_role, db_permission, {"role_id": str(role_id), "permission_id": str(permission_id)})
                    elif role_name is not None and permission_name is not None:
                        db_role = Session.query(role_model.Role).filter(role_model.Role.name == role_name).first()
                        if db_role is None:
                            raise RecordNotFoundError(ip=ip, message="Szerepkör nem található.", extra={"role_name": role_name})
                        db_permission = Session.query(permission_model.Permission).filter(permission_model.Permission.name == permission_name).first()
                        if db_permission is None:
                            raise RecordNotFoundError(ip=ip, message="Jogosultság nem található.", extra={"permission_name": permission_name})
                        return cls._unlink(ip, Session, db_role, db_permission, {"role_name": role_name, "permission_name": permission_name})
                    else:
                        raise AppError(ip=ip, message="Szerepkör és jogosultság leválasztásához vagy a role_id és permission_id paramétert vagy a role_name és permission_name paramétert kell megadni.", extra={})
            except IntegrityError as exc:
                raise DatabaseRecordError(ip=ip, message="Sikertelen szerepkör és jogosultság leválasztás: integritási szabály sérül.", extra={"error_type": type(exc).__name__, "error_message": str(exc)})
            except SQLAlchemyError as exc:
                raise DatabaseError(ip=ip, message="Váratlan adatbázishiba a szerepkör és jogosultság leválasztásakor.", extra={"error_type": type(exc).__name__, "error_message": str(exc)})

    @classmethod
    def _unlink(cls, ip: str | bool, session: Session, db_role: role_model.Role,
                db_permission: permission_model.Permission, log_extra: dict[str, str]) -> Literal[True]:
        db_role_permission = session.query(role_permission_model.RolePermission).filter(
            role_permission_model.RolePermission.role_id == db_role.id,
            role_permission_model.RolePermission.permission_id == db_permission.id
        ).first()
        if db_role_permission is None:
            raise RecordNotFoundError(ip=ip, message="Szerepkör és jogosultság kapcsolat nem található.", extra=log_extra)
        audit.record(session, AuditAction.ROLE_PERMISSIONS_CHANGED, target_type="role",
                     target_id=db_role.id, details={"permission": db_permission.name})
        session.delete(db_role_permission)
        session.commit()
        logger.info(ip, log_extra, "Szerepkör és jogosultság leválasztva.")
        return True
