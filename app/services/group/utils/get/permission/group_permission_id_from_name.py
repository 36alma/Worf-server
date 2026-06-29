from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, RecordNotFoundError
from db.session import SessionLocal
from models import group_permissions_model


class GetGroupPermissionIDFromName:
    """
    Group permission ID lekérdezése név alapján.

    A lekérdezés közvetlenül a `GroupRolePermissions` táblában keres a
    megadott `group_permission_name` alapján, és az első találat `id` mezőjét
    adja vissza.

    Paraméterek:
    - `ip`: kliens IP naplózáshoz/hibákhoz.
    - `group_permission_name`: keresett jogosultságnév.

    Visszatérés:
    - `UUID`: a jogosultság azonosítója.

    Kivétel:
    - `RecordNotFoundError`: ha nincs ilyen nevű jogosultság.
    - `DatabaseError`: váratlan SQLAlchemy hiba esetén.
    """

    def __new__(cls, ip: str, group_permission_name: str) -> UUID:  # type: ignore[misc]
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_group_permission = (
                        Session.query(group_permissions_model.GroupPermissions)
                        .filter(
                            group_permissions_model.GroupPermissions.name == group_permission_name,
                        )
                        .first()
                    )
                    if db_group_permission is not None:
                        return db_group_permission.id

                    raise RecordNotFoundError(
                        ip=ip,
                        message=(
                            f"(GROUP_PERMISSION_NAME:{group_permission_name}) "
                            "Csoport jogosultsag nem talalhato a megadott nev alapjan."
                        ),
                    )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(GROUP_PERMISSION_NAME:{group_permission_name}) "
                        f"Varatlan adatbazishiba a jogosultsag lekerdezesekor: {exc}"
                    ),
                )
