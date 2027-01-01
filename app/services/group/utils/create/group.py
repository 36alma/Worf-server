from services.audit import writer as audit
from services.audit.actions import AuditAction
from sqlalchemy.exc import IntegrityError, DBAPIError
from models import groups_model
from db.session import SessionLocal
from core import DatabaseError
from uuid import UUID


class CreateGroup():
    """
    Lightweight factory for creating a group record and returning its UUID.

    Workflow:
    - Opens a scoped SQLAlchemy session.
    - Adds a new `Groups` row with the provided `name` and optional `description`.
    - Commits the transaction and returns the persisted group's `id`.

    Errors:
    - Raises `DatabaseError` on integrity violations (e.g., duplicate group name).
    - Raises `DatabaseError` on any lower-level `DBAPIError` emitted by the driver.

    Result:
    - On success, returns the UUID of the newly created group.

    Example:
    ```python
    group_id = CreateGroup(ip="203.0.113.10", name="engineering", description="Core devs")
    print(group_id)  # -> UUID('...')
    ```
    """
    def __new__(cls, ip: str, name: str, description: None | str = None) -> UUID | None:  # type: ignore[misc]
        with SessionLocal() as Session:
            new_group = groups_model.Groups(name=name, description=description)
            Session.add(new_group)
            try:
                Session.flush()
                group_id = new_group.id
                audit.record(Session, AuditAction.GROUP_CREATED, target_type="group", target_id=group_id,
                             group_id=group_id)
                Session.commit()
            except IntegrityError as exc:
                Session.rollback()
                raise DatabaseError(
                    ip=ip, message="Sikertelen csoport létrehozás: integritási szabály sérül.",
                    extra={"error_type": type(exc).__name__})
            except DBAPIError as exc:
                Session.rollback()
                raise DatabaseError(
                    ip=ip, message="Váratlan adatbázishiba a csoport létrehozásakor.",
                    extra={"error_type": type(exc).__name__, "error_detail": str(getattr(exc, "orig", exc))})
        return group_id
