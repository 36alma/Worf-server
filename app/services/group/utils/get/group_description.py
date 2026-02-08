from uuid import UUID
from db.session import SessionLocal
from core import RecordNotFoundError,DatabaseError
from sqlalchemy.exc import SQLAlchemyError
from models import groups_model
class GetGroupDescription():
    """
    Egy csoport leírását adja vissza `group_id` alapján.

    Meghívás példa:
        >>> from uuid import UUID
        >>> description = GetGroupDescription(
        ...     ip="127.0.0.1",
        ...     group_id=UUID("00000000-0000-0000-0000-000000000001"),
        ... )

    Paraméterek:
        ip (str): A hívó IP címe naplózáshoz és hibakontextushoz.
        group_id (UUID): A csoport azonosítója.

    Visszatérési érték:
        str: A csoport mentett leírása.

    Dobható kivételek:
        RecordNotFoundError: Ha a csoport nem létezik, vagy nincs használható leírása.
        DatabaseError: Váratlan adatbázishiba esetén.
    """
    def __new__(cls,ip:str,group_id:UUID):
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_group = Session.query(groups_model.Groups).filter(groups_model.Groups.id == group_id).first()
                    if db_group:
                        description = db_group.description
                        if isinstance(description,str):
                            return description
                        else:
                            raise RecordNotFoundError(
                                ip=ip,
                                message=(
                                    f"(GROUP_ID:{group_id}) "
                                    "A csoporthoz nem található leírás."
                                ),
                            )
                    else:
                        raise RecordNotFoundError(
                            ip=ip,
                            message=(
                                f"(GROUP_ID:{group_id}) "
                                "A megadott csoport nem található."
                            ),
                        )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(GROUP_ID:{group_id}) "
                        f"Váratlan adatbázishiba a csoport leírásának lekérdezésekor: {exc}"
                    ),
                )
