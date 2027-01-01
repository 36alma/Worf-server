from services.audit import writer as audit
from services.audit.actions import AuditAction
from uuid import UUID
from sqlalchemy.exc import SQLAlchemyError
from core import RecordNotFoundError, DatabaseError, logger
from db.session import SessionLocal
from models import group_members_models
from services.group.utils.delete.leaver_access import RevokeLeaverAccess


class DeleteGroupMember():
    """
    Csoporttag törlése egyetlen hívással; közvetlenül a class meghívásával fut, mert a logika a `__new__` metódusban van.

    Meghívás példa:
        >>> from uuid import UUID
        >>> success = DeleteGroupMember(
        ...     ip="127.0.0.1",
        ...     group_member_id=UUID("00000000-0000-0000-0000-000000000003"),
        ... )

    Paraméterek:
        ip (str): A hívó IP címe naplózáshoz és hibajelentéshez.
        group_member_id (UUID): A törlendő csoporttagsági rekord azonosítója.

    Visszatérési érték:
        bool: `True`, ha a csoporttag sikeresen törölve lett.

    Dobható kivételek:
        RecordNotFoundError: Ha a megadott csoporttag rekord nem létezik.
        DatabaseError: Váratlan adatbázishiba törlés közben.
    """
    def __new__(cls, ip: str, group_member_id: UUID):  # type: ignore[misc]
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_group_member = Session.query(
                        group_members_models.GroupMembers).filter(
                        group_members_models.GroupMembers.id == group_member_id).first()
                    if db_group_member:
                        user_id = db_group_member.user_id
                        group_id = db_group_member.group_id
                        Session.delete(db_group_member)
                        RevokeLeaverAccess(Session, group_id, user_id)
                        audit.record(Session, AuditAction.GROUP_MEMBER_REMOVED, target=user_id, group_id=group_id)
                        logger.info(ip, {"user_id": str(user_id), "group_id": str(group_id)}, "Felhasználó törölve a csoportból.")
                        return True
                    else:
                        raise RecordNotFoundError(
                            ip=ip,
                            message="Csoporttag nem található.",
                            extra={"group_member_id": str(group_member_id)},
                        )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message="Váratlan adatbázishiba a csoporttag törlésekor.",
                    extra={"error_type": type(exc).__name__, "group_member_id": str(group_member_id), "error_message": str(exc)},
                )
