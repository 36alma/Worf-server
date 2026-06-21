from uuid import UUID
from sqlalchemy.exc import SQLAlchemyError
from core import RecordNotFoundError, DatabaseError, logger
from db.session import SessionLocal
from models import group_members_models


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
                        logger.info(
                            ip=ip, e=f"Felhasználó törölve a csoportból: USER_ID:{user_id} GROUP_ID:{group_id}")
                        return True
                    else:
                        raise RecordNotFoundError(
                            ip=ip,
                            message=f"(GROUP_MEMBER_ID:{group_member_id}) Csoporttag nem található.",
                        )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(GROUP_MEMBER_ID:{group_member_id}) Váratlan adatbázishiba a csoporttag törlésekor: {exc}"
                    ),
                )
