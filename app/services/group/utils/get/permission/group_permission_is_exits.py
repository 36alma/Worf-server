from core import DatabaseError, logger
from db.session import SessionLocal
from models import group_permissions_model
from sqlalchemy.exc import SQLAlchemyError


class GetGroupPermissionIsExits:
    """
    Csoport jogosultság létezésének ellenőrzése név alapján.

    Paraméterek:
    - `ip`: kliens IP naplózáshoz/hibákhoz.
    - `group_permission_name`: jogosultság neve.

    Visszatérés:
    - `bool`: `True`, ha a jogosultság létezik, különben `False`.

    Kivétel:
    - `DatabaseError`: váratlan SQLAlchemy hiba esetén.
    """

    # type: ignore[misc]
    def __new__(cls, ip: str | bool, group_permission_name: str) -> bool | None:
        with SessionLocal() as Session:
            with Session.begin():
                try:
                    db_group_permission = (
                        Session.query(group_permissions_model.GroupPermissions)
                        .filter(
                            group_permissions_model.GroupPermissions.name
                            == group_permission_name,
                        )
                        .first()
                    )

                    if db_group_permission is not None:
                        logger.debug(ip, {"group_permission_name": str(group_permission_name)}, "Csoport jogosultsag letezik.")
                        return True

                    logger.debug(ip, {"group_permission_name": str(group_permission_name)}, "Csoport jogosultsag nem talalhato.")
                    return False
                except SQLAlchemyError as exc:
                    raise DatabaseError(
                        ip=ip,
                        message="Varatlan adatbazishiba a jogosultsag letezesenek ellenorzese soran.",
                        extra={"error_type": type(exc).__name__, "group_permission_name": str(group_permission_name), "error_message": str(exc)},
                    )
