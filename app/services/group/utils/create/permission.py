from uuid import UUID

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core import DatabaseError, DatabaseRecordError
from db.session import SessionLocal
from models import group_permissions_model


class CreateGroupPermission:
    """
    Globális csoport-jogosultság létrehozása.

    Ez az osztály a `group_permissions` táblába hoz létre új jogosultság
    definíciót, amely később több szerepkörhöz is hozzárendelhető a
    `group_role_permission` bridge táblán keresztül.

    Fontos:
    - itt még nem történik role-hozzárendelés,
    - a létrejövő rekord globális sablonjogosultság.

    Paraméterek:
    - `ip`: kliens IP naplózáshoz/hibákhoz.
    - `group_permission_name`: jogosultság neve.
    - `description`: opcionális leírás.

    Visszatérés:
    - `UUID`: az új permission rekord azonosítója.

    Kivétel:
    - `DatabaseRecordError`: integritási hiba esetén.
    - `DatabaseError`: váratlan SQLAlchemy hiba esetén.
    """

    # type: ignore[misc]
    def __new__(cls, ip: str, group_permission_name: str, description: str | None = None) -> UUID:
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    new_group_permission = group_permissions_model.GroupPermissions(
                        name=group_permission_name,
                        description=description,
                    )
                    Session.add(new_group_permission)
                    Session.flush()
                    return new_group_permission.id
            except IntegrityError as exc:
                raise DatabaseRecordError(
                    ip=ip,
                    message="Could not create global group permission: integrity constraint violated.",
                    extra={"error_type": type(exc).__name__, "group_permission_name": str(group_permission_name), "error_message": str(exc)},
                )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message="Unexpected database error while creating global group permission.",
                    extra={"error_type": type(exc).__name__, "group_permission_name": str(group_permission_name), "error_message": str(exc)},
                )
