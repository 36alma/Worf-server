from uuid import UUID
from models import permission_model
from db.session import SessionLocal
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from core import DatabaseRecordError, DatabaseError, logger


class CreatePermission():
    """
    Jogosultság létrehozására szolgáló helper.

    Használat:
        >>> from services.permissions.utils.create import CreatePermission
        >>> new_id = CreatePermission(
        ...     ip="203.0.113.10",
        ...     name="users.read",
        ...     description="Felhasználók listázása",
        ...     tag=None,
        ... )

    Paraméterek:
        ip (str | bool): kliens IP vagy False, ha nem ismert.
        name (str): a jogosultság egyedi neve.
        description (str): rövid leírás.
        tag (UUID | None): opcionális címke azonosító.

    Visszatérés:
        UUID | str: az új Permission rekord adatbázis azonosítója.

    Kivételek:
        DatabaseRecordError: integritási hiba (pl. duplikált név).
        DatabaseError: bármely egyéb SQLAlchemy hiba a mentés közben.
    """
    def __new__(cls, ip: str | bool, name: str, description: str, tag: UUID | None = None):  # type: ignore[misc]
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    new_permission = permission_model.Permission(
                        name=name, description=description, tag=tag)
                    Session.add(new_permission)
                    Session.commit()
                    logger.info(
                        ip=ip,
                        e=(
                            "Jogosultság létrehozva: "
                            f"{name} (TAG:{tag}, ID:{new_permission.id})"
                        ),
                    )
                    return new_permission.id
            except IntegrityError as exc:
                raise DatabaseRecordError(
                    ip=ip,
                    message=(
                        f"Could not create permission '{name}' with tag {tag}: "
                        f"integrity constraint violated. Details: {exc}"
                    ),
                )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"Unexpected database error while creating permission '{name}' "
                        f"with tag {tag}: {exc}"
                    ),
                )
