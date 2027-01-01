from services.audit import writer as audit
from services.audit.actions import AuditAction
from uuid import UUID
from db.session import SessionLocal
from models import groups_model
from core import AppError, RecordNotFoundError, logger


class ModifyGroup():
    """
    A ModifyGroup osztály példányosításkor azonnal lefuttatja a kért módosításokat
    (a __new__ metódusban). Legalább egy mezőt (group_name vagy group_description)
    meg kell adni; különben AppError-t dob.

    Paraméterek:
    - ip (str): a hívó IP címe naplózáshoz.
    - group_id (UUID): a módosítandó csoport azonosítója.
    - group_name (str | None): új csoportnév; opcionális.
    - group_description (str | None): új leírás; opcionális.

    Működés:
    - Ellenőrzi, hogy a group_id-hez tartozó csoport létezik; ha nem, RecordNotFoundError.
    - A megadott mezőket frissíti tranzakcióban és naplózza.
    - Visszaad egy rövid magyar szöveget a sikeres módosításokról; ha mindkét mező
      módosult, „ és ” kötőszóval fűzi össze az üzeneteket.

    Lehetséges kivételek:
    - RecordNotFoundError: ha a csoport nem található.
    - AppError: ha sem group_name, sem group_description nincs megadva.

    Visszatérés:
    - str: státusz üzenet a végrehajtott változtatásokról.

    Egyszerű példa:
    ```
    msg = ModifyGroup(
        ip="127.0.0.1",
        group_id=UUID("12345678-1234-5678-1234-567812345678"),
        group_name="Fejlesztők",
        group_description="Backend csapat"
    )
    # msg -> "Csoport név módosítva: Fejlesztők és Csoport leírás módosítva: Backend csapat"
    ```
    """
    def __new__(cls, ip: str, group_id: UUID, group_name: str | None = None, group_description: str | None = None):  # type: ignore[misc]
        updates: list[str] = []
        if group_name is not None or group_description is not None:
            check_group_id = cls._check_group_is_exits(ip=ip, group_id=group_id)
            if check_group_id:
                if group_name is not None:
                    edit_group_name_result = cls._edit_group_name(
                        ip=ip, group_id=group_id, new_group_name=group_name)
                    if edit_group_name_result:
                        updates.append(f"Csoport név módosítva: {group_name}")
                if group_description is not None:
                    edit_group_description_result = cls._edit_group_description(
                        ip=ip, group_id=group_id, new_group_description=group_description)
                    if edit_group_description_result:
                        updates.append(f"Csoport leírás módosítva: {group_description}")
                if len(updates) == 1:
                    return updates[0]
                elif len(updates) == 2:
                    return " és ".join(updates)
        else:
            raise AppError(
                ip=ip,
                message="A csoport módosításához add meg a 'group_name' vagy 'group_description' paramétert.",
                extra={})

    @classmethod
    def _check_group_is_exits(cls, ip: str, group_id: UUID):
        with SessionLocal() as Session:
            with Session.begin():
                db_group = Session.query(
                    groups_model.Groups).filter(
                    groups_model.Groups.id == group_id).first()
                if db_group:
                    return True
                else:
                    raise RecordNotFoundError(
                        ip=ip, message="Csoport nem található", extra={"group_id": str(group_id)})

    @classmethod
    def _edit_group_name(cls, ip: str, group_id: UUID, new_group_name: str):
        with SessionLocal() as Session:
            with Session.begin():
                db_group = Session.query(
                    groups_model.Groups).filter(
                    groups_model.Groups.id == group_id).first()
                if db_group:
                    db_group.name = new_group_name
                    audit.record(Session, AuditAction.GROUP_MODIFIED, target_type="group", target_id=group_id,
                                 group_id=group_id, changed_fields=["name"])
                    logger.info(ip, {"group_name": str(db_group.name), "group_id": str(db_group.id)}, "Csoport név módosítva.")
                else:
                    raise RecordNotFoundError(
                        ip=ip, message="Csoport nem található a név módosításához.", extra={"group_id": str(group_id)})
        return True

    @classmethod
    def _edit_group_description(cls, ip: str, group_id: UUID, new_group_description: str):
        with SessionLocal() as Session:
            with Session.begin():
                db_group = Session.query(
                    groups_model.Groups).filter(
                    groups_model.Groups.id == group_id).first()
                if db_group:
                    db_group.description = new_group_description
                    audit.record(Session, AuditAction.GROUP_MODIFIED, target_type="group", target_id=group_id,
                                 group_id=group_id, changed_fields=["description"])
                    logger.info(ip, {"group_description": str(db_group.description), "group_id": str(db_group.id)}, "Csoport leírás módosítva.")
                else:
                    raise RecordNotFoundError(
                        ip=ip, message="Csoport nem található a leírás módosításához.", extra={"group_id": str(group_id)})
        return True
