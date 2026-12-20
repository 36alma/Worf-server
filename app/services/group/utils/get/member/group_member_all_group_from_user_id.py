from db.session import SessionLocal
from models import group_members_models
from core import RecordNotFoundError, DatabaseError
from uuid import UUID
from sqlalchemy.exc import SQLAlchemyError


class GetGroupMemberAllGroupFromUserID():
    """
    Egy felhasználó összes csoportjának azonosítóját adja vissza.

    Meghívás példa:
        >>> from uuid import UUID
        >>> group_ids = GetGroupMemberAllGroupFromUserID(
        ...     ip="127.0.0.1",
        ...     user_id=UUID("00000000-0000-0000-0000-000000000002"),
        ... )

    Paraméterek:
        ip (str): A hívó IP címe naplózáshoz és hibajelentéshez.
        user_id (UUID): Annak a felhasználónak az azonosítója, akinek a csoporttagságait lekérdezzük.
        raise_if_empty (bool): Ha `True`, üres találat esetén hibát dob; ha `False`, üres listát ad vissza.

    Visszatérési érték:
        list[UUID]: A felhasználóhoz tartozó csoportok azonosítóinak listája.

    Dobható kivételek:
        RecordNotFoundError: Ha a felhasználónak nincs egyetlen csoporttagsága sem és `raise_if_empty=True`.
        DatabaseError: Váratlan adatbázishiba a lekérdezés során.
    """
    def __new__(  # type: ignore[misc]
        cls,
        ip: str | bool,
        user_id: UUID,
        raise_if_empty: bool = True,
    ) -> list[UUID]:
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_group_members = (
                        Session.query(group_members_models.GroupMembers)
                        .filter(group_members_models.GroupMembers.user_id == user_id)
                        .all()
                    )

                    if not db_group_members:
                        if not raise_if_empty:
                            return []
                        raise RecordNotFoundError(
                            ip=ip,
                            message=(
                                "Nem található csoporttagság a megadott felhasználóhoz. "
                                "Ellenőrizd, hogy a user_id helyes-e. "
                            ),
                            extra={"user_id": str(user_id)},
                        )

                    group_ids: list[UUID] = [member.group_id for member in db_group_members]
                    return group_ids
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        "A csoporttagságok lekérdezése közben váratlan adatbázishiba történt. "
                        "Próbáld újra később, vagy jelezd az üzemeltetésnek. "
                    ),
                    extra={"error_type": type(exc).__name__, "user_id": str(user_id), "error_message": str(exc)},
                )
