from uuid import UUID
from db.session import SessionLocal
from models import group_members_models
from core import RecordNotFoundError, DatabaseError
from sqlalchemy.exc import SQLAlchemyError


class GetGroupMemberIDFromGroupIDAndUserID():
    """
    Csoporttagsági rekord azonosítójának lekérdezése csoport- és felhasználóazonosító alapján.

    Meghívás példa:
        >>> from uuid import UUID
        >>> group_member_id = GroupGetMemberIDFromGroupIDAndUserID(
        ...     ip="127.0.0.1",
        ...     group_id=UUID("00000000-0000-0000-0000-000000000001"),
        ...     user_id=UUID("00000000-0000-0000-0000-000000000002"),
        ... )

    Paraméterek:
        ip (str): A hívó IP címe naplózáshoz és hibajelentéshez.
        group_id (UUID): A csoport azonosítója.
        user_id (UUID): A felhasználó azonosítója.

    Visszatérési érték:
        UUID: A megtalált csoporttagsági rekord elsődleges kulcsa.

    Dobható kivételek:
        RecordNotFoundError: Ha a megadott csoport-felhasználó pároshoz nem tartozik tagsági rekord.
        DatabaseError: Váratlan adatbázishiba lekérdezés közben.
    """
    def __new__(cls, ip: str, group_id: UUID, user_id: UUID) -> UUID | None:  # type: ignore[misc]
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_group_member = Session.query(
                        group_members_models.GroupMembers).filter(
                        group_members_models.GroupMembers.group_id == group_id,
                        group_members_models.GroupMembers.user_id == user_id).first()
                    if db_group_member:
                        return db_group_member.id
                    else:
                        raise RecordNotFoundError(
                            ip=ip,
                            message="A kért csoporttagság nem található.",
                            extra={"group_id": str(group_id), "user_id": str(user_id)},
                        )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message="Váratlan adatbázishiba a csoporttagság lekérdezésekor.",
                    extra={"error_type": type(exc).__name__, "group_id": str(group_id), "user_id": str(user_id), "error_message": str(exc)},
                )
