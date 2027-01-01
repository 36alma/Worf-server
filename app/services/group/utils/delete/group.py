from services.audit import writer as audit
from services.audit.actions import AuditAction
from typing import Literal
from uuid import UUID
from models import groups_model
from db.session import SessionLocal
from core import RecordNotFoundError, logger


class DeleteGroup():
    """
    Csoport törlő utility, amely a kapott `group_id` alapján megkeresi a csoportot,
    majd tranzakción belül törli az adatbázisból.

    Paraméterek:
    - ip: a hívó IP címe (logoláshoz)
    - group_id: törlendő csoport UUID-ja

    Működés:
    1) Session-t nyit, lekéri a csoportot.
    2) Ha megtalálja, törli és commit-olja a tranzakciót.
    3) Ha nincs ilyen csoport, `RecordNotFoundError` kivételt dob.

    Visszatérési érték:
    - `True` sikeres törléskor.

    Kivétel:
    - RecordNotFoundError: amikor a megadott `group_id` nem létezik.

    Tipikus használat:
    >>> from uuid import UUID
    >>> try:
    ...     DeleteGroup(ip="127.0.0.1", group_id=UUID("11111111-1111-1111-1111-111111111111"))
    ... except RecordNotFoundError as err:
    ...     logger.warning(ip="127.0.0.1", e=str(err))
    Megjegyzés: a context manager biztosítja az automatikus rollbacket/commitot.
    """
    def __new__(cls, ip: str, group_id: UUID) -> Literal[True] | None:  # type: ignore[misc]
        with SessionLocal() as Session:
            with Session.begin():
                db_group = Session.query(
                    groups_model.Groups).filter(
                    groups_model.Groups.id == group_id).first()
                if db_group:
                    audit.record(Session, AuditAction.GROUP_DELETED, target_type="group", target_id=group_id,
                                 group_id=group_id)
                    Session.delete(db_group)
                    logger.info(ip, {"group_name": str(db_group.name), "group_id": str(db_group.id)}, "Csoport törölve.")
                    return True
                else:
                    raise RecordNotFoundError(ip=ip, message="Csoport nem található.", extra={"group_id": str(group_id)})
