from services.role.utils.getroles import GetRoles
import datetime
from uuid import UUID
from services.role.roleid import RoleID
from core import AppError, RecordNotFoundError


class Role():
    """
    Szerepkörök listázására szolgáló service osztály.

    Az osztály a tárolt szerepköröket lekéri, majd az adatbázisban tárolt
    nyers UUID azonosítókat titkosított/maszkolt azonosítóra alakítja.

    Használat:
        ```python
        from services.role.role import Role

        role_service = Role()
        roles = role_service.getallrole(ip="192.0.2.10")
        ```

    Returns:
        A `getallrole` metódus siker esetén `list[dict[str, str | UUID | datetime.datetime | None]]`
        típust ad vissza.

    Raises:
        RecordNotFoundError: Ha nincs elérhető szerepkör.
        AppError: Ha egy szerepkör azonosítója nem UUID formátumú.
        DatabaseError: Ha adatbázis hiba történik a lekérdezés során
            (a `GetRoles` osztályból propagálódik).
    """

    def getallrole(self, ip: str) -> list[dict[str, str | UUID | datetime.datetime | None]] | None:
        """
        Az összes szerepkör lekérdezése és azonosítóinak kódolása.

        Args:
            ip (str): A kérés forrás IP címe hibakezeléshez és naplózáshoz.

        Returns:
            list[dict[str, str | UUID | datetime.datetime | None]]:
                Szerepkör rekordok listája, ahol az `id` mező kódolt azonosító.

        Raises:
            RecordNotFoundError: Ha nem található egyetlen szerepkör sem.
            AppError: Ha a rekordban lévő `id` nem UUID típusú.
            DatabaseError: Ha az adatbázis lekérdezés sikertelen.
        """
        roles = GetRoles(ip=ip)
        if len(roles) != 0:
            for role in roles:
                id = role.get('id')
                if isinstance(id, UUID):
                    role["id"] = RoleID().encode(id)
                else:
                    raise AppError(ip=ip, extra={}, message="A szerepkör azonosító formátuma érvénytelen.")
            return roles
        raise RecordNotFoundError(ip=ip, extra={}, message="Szerepkör nem található.")
