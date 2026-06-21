from db.session import SessionLocal
from uuid import UUID
from models import group_members_models
from core import (
    DatabaseError,
    DatabaseRecordError,
    logger,
    UserNotFoundError,
    RecordNotFoundError,
)
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from utils.checkuseridexists import CheckUserIdExists
from utils.checkgroupidexits import CheckGroupIDExits


class CreateGroupMember:
    """
    Csoporttag létrehozása egyetlen hívással.

    Az osztály példányosítás nélkül hívható, mert a logika a `__new__` metódusban fut.
    A végrehajtás sorrendje:
    1. felhasználó létezésének ellenőrzése,
    2. csoport létezésének ellenőrzése,
    3. tagság létrehozása tranzakcióban.

    Example:
        >>> from uuid import UUID
        >>> member_id = CreateGroupMember(
        ...     ip="127.0.0.1",
        ...     group_id=UUID("00000000-0000-0000-0000-000000000001"),
        ...     user_id=UUID("00000000-0000-0000-0000-000000000002"),
        ... )

    Args:
        ip (str): A hívó IP címe naplózáshoz és hibakezeléshez.
        group_id (UUID): A cél csoport azonosítója.
        user_id (UUID): A hozzáadni kívánt felhasználó azonosítója.

    Returns:
        UUID: A létrehozott `GroupMembers` rekord elsődleges kulcsa.

    Raises:
        UserNotFoundError: Ha a megadott `user_id` nem létezik.
        RecordNotFoundError: Ha a megadott `group_id` nem létezik.
        DatabaseRecordError: Ha a felhasználó már tagja a csoportnak.
        DatabaseError: Egyéb adatbázis hiba mentés közben.
    """

    def __new__(cls, ip: str, group_id: UUID, user_id: UUID) -> UUID:  # type: ignore[misc]
        if CheckUserIdExists(user_id=user_id):
            if CheckGroupIDExits(group_id=group_id, ip=ip):
                with SessionLocal() as Session:
                    try:
                        with Session.begin():
                            new_group_members = group_members_models.GroupMembers(
                                group_id=group_id,
                                user_id=user_id,
                            )
                            Session.add(new_group_members)
                            logger.info(
                                ip=ip,
                                e=f"(USER_ID:{user_id}) hozzáadva a csoporthoz (GROUP_ID:{group_id}).",
                            )
                            return new_group_members.id
                    except IntegrityError as exc:
                        raise DatabaseRecordError(
                            ip=ip,
                            message=(
                                f"(USER_ID:{user_id}, GROUP_ID:{group_id}) "
                                f"A felhasználó már tagja ennek a csoportnak. Részletek: {exc}"
                            ),
                        )
                    except SQLAlchemyError as exc:
                        raise DatabaseError(
                            ip=ip,
                            message=(
                                f"(USER_ID:{user_id}, GROUP_ID:{group_id}) "
                                f"Hiba történt a csoporttag mentése közben. Részletek: {exc}"
                            ),
                        )
            else:
                raise RecordNotFoundError(
                    ip=ip,
                    message=f"(GROUP_ID:{group_id}) A megadott csoport nem található.",
                )
        else:
            raise UserNotFoundError(
                ip=ip,
                message=f"(USER_ID:{user_id}) A megadott felhasználó nem található.",
            )
