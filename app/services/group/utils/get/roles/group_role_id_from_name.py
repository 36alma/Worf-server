from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, RecordNotFoundError
from db.session import SessionLocal
from models import group_roles_model


class GetGroupRoleIDFromName:
    """
    Csoportszerepkör azonosító lekérése csoportazonosító és név alapján.

    A szerepkör neve csak csoporton belül egyedi, ezért a lekérdezés
    `group_id` + `group_role_name` feltételekkel történik.
    """

    def __new__(cls, ip: str, group_id: UUID, group_role_name: str) -> UUID:  # type: ignore[misc]
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_group_role = (
                        Session.query(group_roles_model.GroupRoles)
                        .filter(
                            group_roles_model.GroupRoles.group_id == group_id,
                            group_roles_model.GroupRoles.name == group_role_name,
                        )
                        .first()
                    )

                    if db_group_role is not None:
                        return db_group_role.id

                    raise RecordNotFoundError(
                        ip=ip,
                        message=(
                            f"(GROUP_ID:{group_id} GROUP_ROLE_NAME:{group_role_name}) "
                            "A megadott csoportszerepkör nem található."
                        ),
                    )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(GROUP_ID:{group_id} GROUP_ROLE_NAME:{group_role_name}) "
                        f"Váratlan adatbázishiba a csoportszerepkör lekérdezésekor: {exc}"
                    ),
                )
