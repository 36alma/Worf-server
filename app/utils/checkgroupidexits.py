from core import DatabaseError
from sqlalchemy.exc import SQLAlchemyError
from db.session import SessionLocal
from models import groups_model
from uuid import UUID


class CheckGroupIDExits:
    """
    Csoport azonosító létezésének ellenőrzése.

    Az osztály példányosítás nélkül hívható, mert a logika a `__new__` metódusban fut.

    Example:
        >>> from uuid import UUID
        >>> exists = CheckGroupIDExits(
        ...     group_id=UUID("00000000-0000-0000-0000-000000000001"),
        ...     ip="127.0.0.1",
        ... )

    Args:
        group_id (UUID): Az ellenőrizni kívánt csoport azonosítója.
        ip (str | bool): Opcionális IP cím hibalogoláshoz. Alapértelmezett: `False`.

    Returns:
        bool: `True`, ha a csoport létezik, különben `False`.

    Raises:
        DatabaseError: Ha az ellenőrzés során adatbázishiba történik.
    """

    def __new__(cls, group_id: UUID, ip: str | bool = False) -> bool:  # type: ignore[misc]
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    db_group = (
                        Session.query(groups_model.Groups)
                        .filter(groups_model.Groups.id == group_id)
                        .first()
                    )
                    return db_group is not None
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip,
                extra={"error_type": type(exc).__name__, "group_id": str(group_id), "error_message": str(exc)},
                message="Váratlan adatbázishiba a csoport ellenőrzésekor.",
            )
