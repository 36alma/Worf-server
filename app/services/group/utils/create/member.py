from db.session import SessionLocal
from uuid import UUID
from models import group_members_models
from core import DatabaseError, DatabaseRecordError,logger
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
class CreateGroupMember():
    """
    Egyetlen hívással új csoporttagot hoz létre és visszaadja az adatbázisban létrejött rekord azonosítóját.

    Meghívás: példányosítás nélkül, közvetlenül a class név meghívásával működik, mert a logika a `__new__` metódusban van.
    Példa:
        >>> from uuid import UUID
        >>> group_member_id = CreateGroupMember(
        ...     ip="127.0.0.1",
        ...     group_id=UUID("00000000-0000-0000-0000-000000000001"),
        ...     user_id=UUID("00000000-0000-0000-0000-000000000002"),
        ... )

    Paraméterek:
        ip (str): A hívó IP címe a naplózáshoz és hibakezeléshez.
        group_id (UUID): Annak a csoportnak az azonosítója, amelyhez a felhasználót hozzáadjuk.
        user_id (UUID): A hozzáadni kívánt felhasználó azonosítója.

    Visszatérési érték:
        UUID: A létrehozott `GroupMembers` rekord elsődleges kulcsa. Sikertelen beszúrás esetén kivétel dobódik.

    Dobható kivételek:
        DatabaseRecordError: Ha a felhasználó már tagja a csoportnak (duplikált rekord).
        DatabaseError: Egyéb, váratlan adatbázis hiba esetén.
    """
    def __new__(cls,ip:str,group_id:UUID,user_id:UUID) -> UUID|None:
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    new_group_members = group_members_models.GroupMembers(
                        group_id=group_id,
                        user_id=user_id
                    )
                    Session.add(new_group_members)
                    logger.info(
                        ip=ip,
                        e=f"(USER_ID:{user_id}) hozzáadva a csoporthoz (GROUP_ID:{group_id})."
                    )
                    return new_group_members.id
            except IntegrityError:
                raise DatabaseRecordError(
                    ip=ip,
                    message="A felhasználó már tagja ennek a csoportnak. Nem hozható létre duplikált csoporttag."
                )
            except SQLAlchemyError:
                raise DatabaseError(
                    ip=ip,
                    message="Hiba történt a csoporttag mentése közben. Próbáld meg később újra."
                )
