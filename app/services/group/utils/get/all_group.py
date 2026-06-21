from models import groups_model
from db.session import SessionLocal
from core import RecordNotFoundError, DatabaseError, logger
from sqlalchemy.exc import SQLAlchemyError
from schemas.JSON.group import GroupSchemas
from services.group.utils.get.member.group_member_len_from_group_id import GetGroupMemberLenFromGroupID
from services.group.utils.get.group_id import GroupID


class GetAllGroup():
    """
    Az osszes csoport alapadatait adja vissza kliensbarat listaban.

    Meghivas pelda:
        >>> groups = GetAllGroup(ip="127.0.0.1")

    Parameterek:
        ip (str): A hivo IP cime naplozashoz es hibakontextushoz.

    Visszateresi ertek:
        list[dict[str, str | int | None]]:
            A csoportok listaja, ahol minden elem a kovetkezo mezoket tartalmazza:
            - id (str): Titkositott csoportazonosito.
            - name (str): A csoport neve.
            - description (str | None): A csoport leirasa.
            - member_number (int): A csoport letszama.

    Dobhato kivetelek:
        RecordNotFoundError: Ha nincs egyetlen csoport sem a rendszerben.
        DatabaseError: Varatlan SQLAlchemy/adatbazis hiba eseten.
    """
    def __new__(cls, ip: str) -> list[dict[str, str | int | None]]:  # type: ignore[misc]
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_groups = Session.query(groups_model.Groups).all()
                    if db_groups:
                        groups_list: list[dict[str, str | int | None]] = []
                        for db_group in db_groups:
                            name = db_group.name
                            id = GroupID().encode(db_group.id)
                            description = db_group.description
                            member_number = 0
                            try:
                                member_number = GetGroupMemberLenFromGroupID(
                                    ip=ip, group_id=db_group.id)
                            except RecordNotFoundError:
                                logger.info(ip=ip, e=f"Nincs tag a {db_group.id}-ba")
                            groups_list.append(
                                GroupSchemas(
                                    id=id,
                                    name=name,
                                    description=description,
                                    member_number=member_number).to_dict())
                        return groups_list
                    else:
                        raise RecordNotFoundError(
                            ip=ip,
                            message="Nem található egyetlen csoport sem a lekérdezéshez.",
                        )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=f"Váratlan adatbázishiba történt a csoportok lekérdezése során: {exc}",
                )
