from db.session import SessionLocal
from models import group_members_models
from core import RecordNotFoundError,DatabaseError
from uuid import UUID
from sqlalchemy.exc import SQLAlchemyError
class GetGroupMemberAllFromGroupID():
    """
    Egy adott csoporthoz tartozó összes felhasználó azonosítóját adja vissza.

    Meghívás példa:
        >>> from uuid import UUID
        >>> member_ids = GetGroupMemberAllFromGroupID(
        ...     ip="127.0.0.1",
        ...     group_id=UUID("00000000-0000-0000-0000-000000000001"),
        ... )

    Paraméterek:
        ip (str): A hívó IP címe naplózáshoz és hibajelentéshez.
        group_id (UUID): Annak a csoportnak az azonosítója, amelynek tagjait le akarjuk kérdezni.

    Visszatérési érték:
        list[UUID]: A csoporthoz tartozó felhasználók azonosítóinak listája.

    Dobható kivételek:
        RecordNotFoundError: Ha a megadott csoporthoz nem tartozik egyetlen tag sem.
        DatabaseError: Váratlan adatbázishiba a lekérdezés során.
    """
    def __new__(cls,ip:str,group_id:UUID) -> list[UUID]:
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_group_members = (
                        Session.query(group_members_models.GroupMembers)
                        .filter(group_members_models.GroupMembers.group_id == group_id)
                        .all()
                    )

                    if not db_group_members:
                        raise RecordNotFoundError(
                            ip=ip,
                            message=f"A megadott {group_id} azonosítóval nem találhatóak csoporttagok.",
                        )

                    users_id: list[UUID] = [member.user_id for member in db_group_members]
                    return users_id
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"Adatbázis-hiba történt a csoporttagok lekérdezése közben (group_id: {group_id}). Részletek: {exc}"
                    ),
                )
