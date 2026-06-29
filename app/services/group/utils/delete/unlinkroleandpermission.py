from uuid import UUID

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core import DatabaseError, DatabaseRecordError, RecordNotFoundError
from db.session import SessionLocal
from models import group_role_permission_model


class UnlinkRoleAndPermission:
    """
    Szerepkör-jogosultság kapcsolat törlése a `group_role_permission` táblából.

    A művelet nem törli sem a szerepkört, sem a globális jogosultságot,
    kizárólag a köztük lévő hozzárendelést.

    Paraméterek:
    - `ip`: kliens IP naplózáshoz/hibákhoz.
    - `group_role_id`: a csoportszerepkör azonosítója.
    - `group_permission_id`: a globális jogosultság azonosítója.

    Visszatérés:
    - `True`: ha a kapcsolat sikeresen törölve lett.

    Kivétel:
    - `RecordNotFoundError`: ha a kapcsolat nem létezik.
    - `DatabaseRecordError`: integritási hiba esetén.
    - `DatabaseError`: váratlan SQLAlchemy hiba esetén.
    """

    # type: ignore[misc]
    def __new__(cls, ip: str, group_role_id: UUID, group_permission_id: UUID) -> bool:
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_link = (
                        Session.query(group_role_permission_model.GroupRolePermission)
                        .filter(
                            group_role_permission_model.GroupRolePermission.group_role_id == group_role_id,
                            group_role_permission_model.GroupRolePermission.group_permission_id == group_permission_id,
                        )
                        .first()
                    )
                    if db_link is None:
                        raise RecordNotFoundError(
                            ip=ip,
                            message=(
                                f"(GROUP_ROLE_ID:{group_role_id}, GROUP_PERMISSION_ID:{group_permission_id}) "
                                "A role-permission kapcsolat nem talalhato."
                            ),
                        )

                    Session.delete(db_link)
                    return True
            except IntegrityError as exc:
                raise DatabaseRecordError(
                    ip=ip,
                    message=(
                        f"(GROUP_ROLE_ID:{group_role_id}, GROUP_PERMISSION_ID:{group_permission_id}) "
                        f"A role-permission kapcsolat torlese sikertelen: integritasi szabaly sert. {exc}"
                    ),
                )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(GROUP_ROLE_ID:{group_role_id}, GROUP_PERMISSION_ID:{group_permission_id}) "
                        f"Varatlan adatbazishiba a role-permission unlink muveletnel: {exc}"
                    ),
                )
