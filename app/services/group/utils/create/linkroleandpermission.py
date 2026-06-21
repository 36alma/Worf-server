from uuid import UUID

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from core import AppError, DatabaseError, DatabaseRecordError, RecordNotFoundError
from db.session import SessionLocal
from models import group_permissions_model, group_role_permission_model, group_roles_model


class LinkRoleAndPermission:
    """
    Szerepkör és globális jogosultság összekapcsolása bridge táblában.

    Működés:
    1. Ellenőrzi, hogy a megadott `group_role_id` létezik.
    2. Ellenőrzi, hogy a megadott `group_permission_id` létezik.
    3. Ellenőrzi, hogy a kapcsolat nem létezik-e már.
    4. Létrehozza a rekordot a `group_role_permission` táblában.

    Paraméterek:
    - `ip`: kliens IP naplózáshoz/hibákhoz.
    - `group_role_id`: a csoportszerepkör azonosítója.
    - `group_permission_id`: a globális jogosultság azonosítója.

    Visszatérés:
    - `UUID`: az új bridge rekord (`group_role_permission.id`) azonosítója.

    Kivétel:
    - `RecordNotFoundError`: ha role vagy permission nem található.
    - `AppError`: ha a kapcsolat már létezik.
    - `DatabaseRecordError`: integritási hiba esetén.
    - `DatabaseError`: váratlan SQLAlchemy hiba esetén.
    """

    def __new__(  # type: ignore[misc]
        cls,
        ip: str,
        group_role_id: UUID,
        group_permission_id: UUID,
    ) -> UUID:
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_group_role = (
                        Session.query(group_roles_model.GroupRoles)
                        .filter(group_roles_model.GroupRoles.id == group_role_id)
                        .first()
                    )
                    if db_group_role is None:
                        raise RecordNotFoundError(
                            ip=ip,
                            message=f"(GROUP_ROLE_ID:{group_role_id}) Csoportszerep nem található.",
                        )

                    db_group_permission = (
                        Session.query(group_permissions_model.GroupPermissions)
                        .filter(group_permissions_model.GroupPermissions.id == group_permission_id)
                        .first()
                    )
                    if db_group_permission is None:
                        raise RecordNotFoundError(
                            ip=ip,
                            message=(
                                f"(GROUP_PERMISSION_ID:{group_permission_id}) "
                                "Csoport jogosultság nem található."
                            ),
                        )

                    db_link = (
                        Session.query(group_role_permission_model.GroupRolePermission)
                        .filter(
                            group_role_permission_model.GroupRolePermission.group_role_id == group_role_id,
                            group_role_permission_model.GroupRolePermission.group_permission_id == group_permission_id,
                        )
                        .first()
                    )
                    if db_link is not None:
                        raise AppError(
                            ip=ip,
                            message=(
                                f"(GROUP_ROLE_ID:{group_role_id}, GROUP_PERMISSION_ID:{group_permission_id}) "
                                "A role-permission kapcsolat mar letezik."
                            ),
                        )

                    new_link = group_role_permission_model.GroupRolePermission(
                        group_role_id=group_role_id,
                        group_permission_id=group_permission_id,
                    )
                    Session.add(new_link)
                    Session.flush()
                    return new_link.id
            except IntegrityError as exc:
                raise DatabaseRecordError(
                    ip=ip,
                    message=(
                        f"(GROUP_ROLE_ID:{group_role_id}, GROUP_PERMISSION_ID:{group_permission_id}) "
                        f"A role-permission kapcsolat letrehozasa sikertelen: integritasi szabaly sert. {exc}"
                    ),
                )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(GROUP_ROLE_ID:{group_role_id}, GROUP_PERMISSION_ID:{group_permission_id}) "
                        f"Varatlan adatbazishiba a role-permission link letrehozasakor: {exc}"
                    ),
                )
