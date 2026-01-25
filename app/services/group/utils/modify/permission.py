from db.session import SessionLocal
from models import group_permissions_model
from core import RecordNotFoundError, DatabaseRecordError, DatabaseError, logger
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from uuid import UUID


class ModifyGroupPermission:
    def __new__(cls,ip: str,group_permission_id: UUID,group_permission_name: str | None = None,group_permission_description: str | None = None,):
        if group_permission_name is None and group_permission_description is None:
            return None

        updates: list[str] = []

        with SessionLocal() as Session:
            try: 
                with Session.begin():
                    db_group_permission = (
                        Session.query(group_permissions_model.GroupRolePermissions)
                        .filter(group_permissions_model.GroupRolePermissions.id == group_permission_id)
                        .first()
                    )

                    if db_group_permission:
                        if group_permission_name is not None:
                            db_group_permission.name = group_permission_name
                            updates.append(f"Csoport jogosultság név módosítva: {group_permission_name}")
                            logger.info(
                                ip=ip,
                                e=(
                                    f"Csoport jogosultság név módosítva: {db_group_permission.name} "
                                    f"(id: {db_group_permission.id})"
                                )
                            )

                        if group_permission_description is not None:
                            db_group_permission.description = group_permission_description
                            updates.append(f"Csoport jogosultság leírás módosítva: {group_permission_description}")
                            logger.info(
                                ip=ip,
                                e=(
                                    f"Csoport jogosultság leírás módosítva: {db_group_permission.description} "
                                    f"(id: {db_group_permission.id})"
                                )
                            )
                    else:
                        raise RecordNotFoundError(ip=ip,message=f"(GROUP_PERMISSION_ID:{group_permission_id}) Csoport jogosultság nem található a módosításhoz.",)
                if len(updates) == 1:
                    return updates[0]
                elif len(updates) == 2:
                    return " és ".join(updates)
                return None
            except IntegrityError as exc:
                raise DatabaseRecordError(
                    ip=ip,
                    message=(
                        f"(GROUP_PERMISSION_ID:{group_permission_id}) A csoport jogosultság módosítása sikertelen: "
                        f"integritási szabály sérült. Részletek: {exc}"
                    ),
                )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(GROUP_PERMISSION_ID:{group_permission_id}) Váratlan adatbázishiba a csoport jogosultság "
                        f"módosításakor: {exc}"
                    ),
                )
