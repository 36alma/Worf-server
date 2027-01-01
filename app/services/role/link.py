from services.audit import writer as audit
from services.audit.actions import AuditAction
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
                            audit.record(Session, AuditAction.ROLE_PERMISSIONS_CHANGED, target_type="role",
                                         target_id=db_role.id, details={"permission": db_permission.name})
                            Session.commit()
                            logger.info(
                                ip, {"role_name": role_name, "permission_name": permission_name},
                                "Szerepkör összekapcsolva a jogosultsággal.")
                            return True
                        else:
                            raise RecordNotFoundError(
                                ip=ip, message="Jogosultság nem található.", extra={"permission_name": permission_name})
                    else:
                        raise RecordNotFoundError(
                            ip=ip, message="Szerepkör nem található.", extra={"role_name": role_name})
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
                            audit.record(Session, AuditAction.ROLE_PERMISSIONS_CHANGED, target_type="role",
                                         target_id=db_role.id, details={"permission": db_permission.name})
                            Session.commit()
                            logger.info(
                                ip, {"role_id": str(role_id), "permission_id": str(permission_id)}, "Szerepkör összekapcsolva a jogosultsággal.")
                            return True
                        else:
                            raise RecordNotFoundError(
                                ip=ip, message="Jogosultság nem található.", extra={"permission_id": str(permission_id)})
                    else:
                        raise RecordNotFoundError(
                            ip=ip, message="Szerepkör nem található.", extra={"role_id": str(role_id)})
                else:
                    raise AppError(
                        ip=ip,
                        message="Szerepkör és jogosultság összekapcsolásához vagy a role_id vagy a role_name és permission_id vagy permission_name paramétert kell megadni.",
                        extra={})
            except IntegrityError as exc:
                raise DatabaseRecordError(
                    ip=ip,
                    message="Sikertelen szerepkör és jogosultság összekapcsolás: integritási szabály sérül.",
                    extra={"error_type": type(exc).__name__, "error_message": str(exc)})
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip, message="Váratlan adatbázishiba a szerepkör és jogosultság összekapcsolásakor.", extra={"error_type": type(exc).__name__, "error_message": str(exc)})
