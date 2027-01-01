from services.audit import writer as audit
from services.audit.actions import AuditAction
from uuid import UUID
from db.session import SessionLocal
from models import group_roles_model
from core import RecordNotFoundError, DatabaseRecordError, DatabaseError
from sqlalchemy.exc import IntegrityError, SQLAlchemyError


class DeleteGroupRole:
    """
    Csoportszerep törlését végző segédosztály.

    Használat:
        Az osztály közvetlenül meghívható konstruktor-szerűen:
        `DeleteGroupRole(ip=..., group_role_id=...)`.

    Args:
        ip (str): A kérés indítójának IP címe naplózáshoz és hibakezeléshez.
        group_role_id (UUID): A törlendő csoportszerep azonosítója.

    Returns:
        Literal[True]: Sikeres törlés esetén mindig `True`.
        Más visszatérési érték nincs; hiba esetén kivételt dob.

    Raises:
        RecordNotFoundError: Ha a `group_role_id` nem található.
        DatabaseRecordError: Ha integritási sértés történik törlés közben.
        DatabaseError: Ha egyéb SQLAlchemy/adatbázis hiba történik.

    Example:
        ```python
        from uuid import UUID
        from services.group.utils.delete.role import DeleteGroupRole

        result = DeleteGroupRole(
            ip="192.0.2.10",
            group_role_id=UUID("12345678-1234-1234-1234-1234567890ab"),
        )
        print(result)  # True
        ```
    """

    def __new__(cls, ip: str, group_role_id: UUID) -> bool:  # type: ignore[misc]
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_group_role = (
                        Session.query(group_roles_model.GroupRoles)
                        .filter(group_roles_model.GroupRoles.id == group_role_id)
                        .first()
                    )
                    if db_group_role:
                        audit.record(Session, AuditAction.GROUP_ROLE_DELETED, target_type="group_role",
                                     target_id=group_role_id, group_id=db_group_role.group_id)
                        Session.delete(db_group_role)
                        return True
                    else:
                        raise RecordNotFoundError(
                            ip=ip,
                            message="Csoportszerep nem található.",
                            extra={"group_role_id": str(group_role_id)},
                        )
            except IntegrityError as exc:
                raise DatabaseRecordError(
                    ip=ip,
                    message="A csoportszerep törlése sikertelen: integritási szabály sérült.",
                    extra={"error_type": type(exc).__name__, "group_role_id": str(group_role_id), "error_message": str(exc)},
                )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message="Váratlan adatbázishiba a csoportszerep törlésekor.",
                    extra={"error_type": type(exc).__name__, "group_role_id": str(group_role_id), "error_message": str(exc)},
                )
