from db.session import SessionLocal
from models import group_permissions_model
from core import RecordNotFoundError, DatabaseRecordError, DatabaseError, logger
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from uuid import UUID


class ModifyGroupPermission:
    """
    Globális csoport-jogosultság módosítása.

    A művelet a `group_permissions` rekord nevét és/vagy leírását frissíti
    tranzakción belül. A szerepkör-linkeket nem érinti, csak a központi
    permission definíció mezőit.

    Paraméterek:
    - `ip`: kliens IP naplózáshoz/hibákhoz.
    - `group_permission_id`: módosítandó globális jogosultság azonosító.
    - `group_permission_name`: új név (opcionális).
    - `group_permission_description`: új leírás (opcionális).

    Visszatérés:
    - `str`: összefoglaló üzenet a végrehajtott módosításokról.
    - `None`: ha nem érkezett módosítandó mező vagy nem történt változás.

    Kivétel:
    - `RecordNotFoundError`: ha a rekord nem található.
    - `DatabaseRecordError`: integritási hiba esetén.
    - `DatabaseError`: váratlan SQLAlchemy hiba esetén.
    """
    def __new__(cls, ip: str, group_permission_id: UUID, group_permission_name: str | None = None, group_permission_description: str | None = None,):  # type: ignore[misc]
        if group_permission_name is None and group_permission_description is None:
            return None

        updates: list[str] = []

        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_group_permission = (
                        Session.query(group_permissions_model.GroupPermissions)
                        .filter(group_permissions_model.GroupPermissions.id == group_permission_id)
                        .first()
                    )

                    if db_group_permission:
                        if group_permission_name is not None:
                            db_group_permission.name = group_permission_name
                            updates.append(
                                f"Csoport jogosultság név módosítva: {group_permission_name}")
                            logger.info(ip, {"group_permission_name": str(db_group_permission.name), "group_permission_id": str(db_group_permission.id)}, "Csoport jogosultság név módosítva.")

                        if group_permission_description is not None:
                            db_group_permission.description = group_permission_description
                            updates.append(
                                f"Csoport jogosultság leírás módosítva: {group_permission_description}")
                            logger.info(ip, {"group_permission_description": str(db_group_permission.description), "group_permission_id": str(db_group_permission.id)}, "Csoport jogosultság leírás módosítva.")
                    else:
                        raise RecordNotFoundError(
                            ip=ip,
                            message="Csoport jogosultság nem található a módosításhoz.",
                            extra={"group_permission_id": str(group_permission_id)},
                        )
                if len(updates) == 1:
                    return updates[0]
                elif len(updates) == 2:
                    return " és ".join(updates)
                return None
            except IntegrityError as exc:
                raise DatabaseRecordError(
                    ip=ip,
                    message="A csoport jogosultság módosítása sikertelen: integritási szabály sérült.",
                    extra={"error_type": type(exc).__name__, "group_permission_id": str(group_permission_id), "error_message": str(exc)},
                )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message="Váratlan adatbázishiba a csoport jogosultság módosításakor.",
                    extra={"error_type": type(exc).__name__, "group_permission_id": str(group_permission_id), "error_message": str(exc)},
                )
