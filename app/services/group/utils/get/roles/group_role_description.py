from typing import Literal
from uuid import UUID
from core import RecordNotFoundError
from db.session import SessionLocal
from models import group_roles_model


class GetGroupRoledescription:
    """
    Egyetlen csoportszerepkör leírását adja vissza.

    Működés:
    - `__new__` lekéri a megadott `group_role_id` rekordját tranzakción belül.
    - Ha a rekord létezik és van `description` mezője, a szöveget adja vissza.
    - Ha a rekord létezik, de nincs leírás, `False`-t ad vissza.
    - Ha a rekord nem található, `RecordNotFoundError` kivételt dob, amely az `ip` címet is rögzíti.

    Visszatérés:
    - `str`: a szerepkör leírása, ha kitöltött.
    - `False`: ha a szerepkör létezik, de nincs leírás.

    Kivétel:
    - `RecordNotFoundError`: amikor a `group_role_id` nem létezik az adatbázisban.

    Példa:
    ```python
    description = GetGroupRoledescription(ip="203.0.113.5", group_role_id=role_id)
    if description:
        print(description)
    else:
        print("Nincs leírás a szerepkörhöz.")
    ```
    """
    def __new__(cls, ip: str, group_role_id: UUID) -> str | Literal[False]:  # type: ignore[misc]
        with SessionLocal() as Session:
            with Session.begin():
                db_group_role = (
                    Session.query(group_roles_model.GroupRoles)
                    .filter(group_roles_model.GroupRoles.id == group_role_id)
                    .first()
                )

                if db_group_role:
                    if db_group_role.description:
                        return db_group_role.description
                    else:
                        return False
                raise RecordNotFoundError(
                    ip=ip,
                    message=(
                        f"(GROUP_ROLE_ID:{group_role_id}) "
                        "A megadott csoportszerepkör nem található."
                    ),
                )
