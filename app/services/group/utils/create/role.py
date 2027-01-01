from services.audit import writer as audit
from services.audit.actions import AuditAction
from uuid import UUID
from db.session import SessionLocal
from models import group_roles_model
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from core import DatabaseRecordError, DatabaseError


class CreateGroupRole:
    """
    Csoporthoz tartozó szerepkör létrehozását végző segédosztály.

    Akkor használd, amikor egy létező csoport számára új szerepkört kell
    rögzíteni az adatbázisban, és a nyers SQLAlchemy kivételeket egységes,
    alkalmazásszintű hibákká szeretnéd fordítani. Megoldja, hogy a
    tranzakciót biztonságosan kezelje, valamint az integritási hibákat
    (pl. duplikált név vagy hiányzó idegen kulcs) jól értelmezhető
    kivételekké alakítsa.

    Új szerepkört hoz létre az adott csoporthoz és visszaadja a rekord UUID-ját.

    Args:
        ip (str): A kérés forrás IP-címe, amely bekerül a hibanaplóba.
        group_id (UUID): Annak a csoportnak az azonosítója, amelyhez a szerepkört létrehozzuk.
        role_name (str): A szerepkör neve; az adatbázisban egyedinek kell lennie a csoporton belül.
        role_description (str, optional): Opcionális, szabad szöveges leírás a szerepkörről. Alapértelmezés: None.

    Returns:
        UUID: Az újonnan létrehozott szerepkör azonosítója.

    Raises:
        DatabaseRecordError: Integritási hiba esetén (pl. már létező név vagy érvénytelen group_id).
        DatabaseError: Bármilyen egyéb, váratlan SQLAlchemy hiba esetén.

    Example:
        >>> from uuid import UUID
        >>> try:
        ...     new_role_id = CreateGroupRole(
        ...         ip="203.0.113.10",
        ...         group_id=UUID("12345678-1234-5678-1234-567812345678"),
        ...         role_name="moderator",
        ...         role_description="Jogosultságok a bejegyzések moderálásához.",
        ...     )
        ...     print(new_role_id)
        ... except DatabaseRecordError as exc:
        ...     print(f"Integritási hiba: {exc}")
        ... except DatabaseError as exc:
        ...     print(f"Adatbázis hiba: {exc}")
    """

    # type: ignore[misc]
    def __new__(cls, ip: str, group_id: UUID, role_name: str,
                role_description: str | None = None) -> UUID:

        with SessionLocal() as Session:
            try:
                with Session.begin():
                    new_group_role = group_roles_model.GroupRoles(
                        group_id=group_id,
                        name=role_name,
                        description=role_description
                    )
                    Session.add(new_group_role)
                    group_role_id = new_group_role.id
                    Session.flush()
                    audit.record(Session, AuditAction.GROUP_ROLE_CREATED, target_type="group_role",
                                 target_id=new_group_role.id, group_id=group_id)
                    return group_role_id
            except IntegrityError as exc:
                raise DatabaseRecordError(
                    ip=ip,
                    message="Could not create group role: integrity constraint violated.",
                    extra={"error_type": type(exc).__name__, "role_name": str(role_name), "group_id": str(group_id), "error_message": str(exc)},
                )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message="Unexpected database error while creating group role.",
                    extra={"error_type": type(exc).__name__, "role_name": str(role_name), "group_id": str(group_id), "error_message": str(exc)},
                )
