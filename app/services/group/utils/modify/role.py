from services.audit import writer as audit
from services.audit.actions import AuditAction
from uuid import UUID
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from core import AppError, RecordNotFoundError, DatabaseError, DatabaseRecordError
from db.session import SessionLocal
from models import group_roles_model


class ModifyRole():
    """
    Csoportszerepek adatbázisbeli módosítását végrehajtó szolgáltatás.

    Akkor használd, ha egy meglévő csoportszerep nevét vagy leírását (vagy mindkettőt)
    szeretnéd frissíteni. Gondoskodik arról, hogy legalább egy módosítandó mező meg legyen adva,
    és biztonságosan tranzakcióban írja az adatbázist, kezelve a gyakori adatbázis‑hibákat.

    A metódus az elvégzett változtatásokat emberi olvasásra alkalmas üzenetként adja vissza,
    így a felsőbb rétegek azonnal felhasználhatják logoláshoz vagy API‑válaszhoz.

    Csoportszerep nevének és/vagy leírásának módosítása.

        Args:
            ip (str): A kliens IP címe a naplózáshoz és hibajelentéshez. Kötelező.
            group_role_id (UUID): A módosítandó csoportszerep azonosítója. Kötelező.
            group_role_name (str, optional): Az új szerepkörnév. Ha None, nem módosítjuk. Alapértelmezett: None.
            group_role_description (str, optional): Az új szerepkörleírás. Ha None, nem módosítjuk. Alapértelmezett: None.

        Returns:
            str: Az elvégzett módosítás(ok)ról szóló üzenet
                 (pl. "Szerepkör név módosítva: Admin" vagy "Szerepkör név módosítva: Admin és Szerepkör leírás módosítva: ...").

        Raises:
            AppError: Ha sem `group_role_name`, sem `group_role_description` nincs megadva.
            RecordNotFoundError: Ha a megadott `group_role_id` nem található az adatbázisban.
            DatabaseRecordError: Integritási hiba esetén (pl. névütközés vagy sértett constraint).
            DatabaseError: Egyéb váratlan SQLAlchemy adatbázis-hiba esetén.

        Example:
            >>> ModifyRole(
            ...     ip="203.0.113.5",
            ...     group_role_id=UUID("123e4567-e89b-12d3-a456-426614174000"),
            ...     group_role_name="Projektvezető"
            ... )
            'Szerepkör név módosítva: Projektvezető'
    """
    def __new__(cls, ip: str, group_role_id: UUID, group_role_name: str | None = None, group_role_description: str | None = None):  # type: ignore[misc]
        if group_role_name is None and group_role_description is None:
            raise AppError(
                ip=ip,
                message="A csoportszerep módosításához add meg a 'group_role_name' vagy 'group_role_description' paramétert.",
                extra={},
            )
        updates: list[str] = []
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_group_role = Session.query(
                        group_roles_model.GroupRoles).filter(
                        group_roles_model.GroupRoles.id == group_role_id).first()
                    if db_group_role:
                        if group_role_name is not None:
                            db_group_role.name = group_role_name
                            updates.append(f"Szerepkör név módosítva: {group_role_name}")
                        if group_role_description is not None:
                            db_group_role.description = group_role_description
                            updates.append(f"Szerepkör leírás módosítva: {group_role_description}")
                        audit.record(Session, AuditAction.GROUP_ROLE_MODIFIED, target_type="group_role",
                                     target_id=group_role_id, group_id=db_group_role.group_id)
                        if len(updates) == 1:
                            return updates[0]
                        if len(updates) == 2:
                            return " és ".join(updates)
                    else:
                        raise RecordNotFoundError(
                            ip=ip, message="A megadott csoportszerep nem található.", extra={"group_role_id": str(group_role_id)})
            except IntegrityError as exc:
                raise DatabaseRecordError(
                    ip=ip,
                    message="A csoportszerep módosítása sikertelen: integritási szabály sérült (pl. ütköző név).",
                    extra={"error_type": type(exc).__name__, "group_role_id": str(group_role_id), "error_message": str(exc)},
                )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message="Váratlan adatbázishiba a csoportszerep módosításakor.",
                    extra={"error_type": type(exc).__name__, "group_role_id": str(group_role_id), "error_message": str(exc)},
                )
