from uuid import UUID

from core import RecordNotFoundError
from db.session import SessionLocal
from models import group_roles_model


class GetGroupRoleName:
    """Csoportszerepkör neve lekérdezéshez segédosztály.

    Működés: a megadott `group_role_id` alapján lekéri az adott csoportszerepkört,
    és visszaadja a `name` mezőt. Ha a rekord nem létezik, `RecordNotFoundError`
    kivételt dob, amely tartalmazza a hívó IP-t és a hiányzó azonosítót.

    Példa:
        ```python
        from uuid import UUID

        role_id = UUID("12345678-1234-5678-1234-567812345678")
        role_name = GetGroupRoleName(ip="203.0.113.5", group_role_id=role_id)
        print(role_name)  # -> "admin"
        ```

    :raises RecordNotFoundError: ha a kért csoportszerepkör nem található.
    :return: a megtalált csoportszerepkör neve.
    """

    def __new__(cls, ip: str, group_role_id: UUID) -> str:  # type: ignore[misc]
        with SessionLocal() as Session:
            with Session.begin():
                db_group_role = (
                    Session.query(group_roles_model.GroupRoles)
                    .filter(group_roles_model.GroupRoles.id == group_role_id)
                    .first()
                )

                if db_group_role:
                    return db_group_role.name

                raise RecordNotFoundError(
                    ip=ip,
                    message=(
                        f"(GROUP_ROLE_ID:{group_role_id}) "
                        "A megadott csoportszerepkör nem található."
                    ),
                )
