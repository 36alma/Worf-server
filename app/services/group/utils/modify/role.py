from uuid import UUID
from sqlalchemy.exc import IntegrityError,SQLAlchemyError
from core import AppError, RecordNotFoundError, DatabaseError,DatabaseRecordError
from db.session import SessionLocal
from models import group_roles_model


class ModifyRole():
    def __new__(cls,ip: str,group_role_id: UUID,group_role_name: str | None = None,group_role_description: str | None = None):
        if group_role_name is None and group_role_description is None:
            raise AppError(
                ip=ip,
                message="A csoportszerep módosításához add meg a 'group_role_name' vagy 'group_role_description' paramétert.",
            )
        updates: list[str] = []
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_group_role = Session.query(group_roles_model.GroupRoles).filter(group_roles_model.GroupRoles.id == group_role_id).first()
                    if db_group_role:
                        if group_role_name is not None:
                            db_group_role.name = group_role_name
                            updates.append(f"Szerepkör név módosítva: {group_role_name}")
                        if group_role_description is not None:
                            db_group_role.description = group_role_description
                            updates.append(f"Szerepkör leírás módosítva: {group_role_description}")
                        if len(updates) == 1:
                            return updates[0]
                        if len(updates) == 2:
                            return " és ".join(updates)
                    else:
                        raise RecordNotFoundError(ip=ip, message=f"A megadott csoportszerep nem található azonosítóval: {group_role_id}")
            except IntegrityError as exc:
                raise DatabaseRecordError(
                    ip=ip,
                    message=(
                        f"(GROUP_ROLE_ID:{group_role_id}) A csoportszerep módosítása sikertelen: "
                        f"integritási szabály sérült (pl. ütköző név). Részletek: {exc}"
                    ),
                )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(GROUP_ROLE_ID:{group_role_id}) Váratlan adatbázishiba a csoportszerep módosításakor: {exc}"
                    ),
                )
        
