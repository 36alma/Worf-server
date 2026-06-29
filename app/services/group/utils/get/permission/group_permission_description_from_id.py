from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, RecordNotFoundError
from db.session import SessionLocal
from models import group_permissions_model


class GetGroupPermissionDescriptionFromID:
    """
    Group permission leírás lekérdezése azonosító alapján.

    Paraméterek:
    - `ip`: kliens IP naplózáshoz/hibákhoz.
    - `group_permission_id`: jogosultság azonosító.

    Visszatérés:
    - `str | None`: a jogosultság leírása.

    Kivétel:
    - `RecordNotFoundError`: ha a permission nem található a megadott ID alapján.
    - `DatabaseError`: váratlan SQLAlchemy hiba esetén.
    """

    def __new__(cls, ip: str, group_permission_id: UUID) -> str | None:  # type: ignore[misc]
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_group_permission = (
                        Session.query(group_permissions_model.GroupPermissions)
                        .filter(
                            group_permissions_model.GroupPermissions.id == group_permission_id,
                        )
                        .first()
                    )
                    if db_group_permission is not None:
                        return db_group_permission.description

                    raise RecordNotFoundError(
                        ip=ip,
                        message=(
                            f"(PERMISSION_ID:{group_permission_id}) "
                            "Csoport jogosultsag nem talalhato a megadott azonosito alapjan."
                        ),
                    )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(PERMISSION_ID:{group_permission_id}) "
                        f"Varatlan adatbazishiba a jogosultsag lekerdezesekor: {exc}"
                    ),
                )
