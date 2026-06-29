from uuid import UUID

from core import DatabaseError, logger
from db.session import SessionLocal
from models import group_roles_model
from sqlalchemy.exc import SQLAlchemyError


class GetGroupRoleIsExits:
    """Csoportszerepkör létezésének ellenőrzése név és csoport azonosító alapján.

    Ez a segédosztály egyetlen adatbázis-lekérdezéssel eldönti, hogy egy adott
    csoporton belül létezik-e a megadott nevű szerepkör. Az osztály közvetlenül
    hívható (nem példányosítással), mert a logikát a `__new__` metódus valósítja
    meg, és azonnal egy logikai értéket ad vissza.

    Mikor és miért használjuk:
    - Szerepkör létrehozása előtt duplikáció ellenőrzésre.
    - Jogosultságkezelési folyamatokban validációra.
    - Olyan helyeken, ahol gyorsan kell eldönteni, hogy a szerepkör már létezik-e.

    Milyen problémát old meg:
    - Egységesíti a szerepkör-létezés ellenőrzést.
    - Tranzakciós kontextusban futtatja a lekérdezést.
    - Adatbázishiba esetén domain-szintű (`DatabaseError`) kivételt dob.

    Attributes:
        Nincs perzisztens példányattribútum, mert az osztály visszatérési
        értéket ad a `__new__` metódusból.

    Használati példa:
        ```python
        from uuid import UUID
        from core import DatabaseError
        from services.group.utils.get.roles.group_role_is_exits import GetGroupRoleIsExits

        group_id = UUID("12345678-1234-5678-1234-567812345678")
        role_name = "admin"

        # 1. Alapvető használat
        exists = GetGroupRoleIsExits(
            ip="203.0.113.10",
            group_id=group_id,
            group_role_name=role_name,
        )
        if exists:
            print("A szerepkör már létezik.")
        else:
            print("A szerepkör még nem létezik.")

        # 2. Hibakezelés
        try:
            exists = GetGroupRoleIsExits(
                ip="203.0.113.10",
                group_id=group_id,
                group_role_name=role_name,
            )
            print(f"Ellenőrzés eredménye: {exists}")
        except DatabaseError as err:
            print(f"Adatbázishiba történt: {err}")

        # 3. Komplexebb használat: csak akkor hozunk létre új szerepkört,
        # ha az még nem létezik
        try:
            if not GetGroupRoleIsExits(
                ip="203.0.113.10",
                group_id=group_id,
                group_role_name="moderator",
            ):
                # itt következhetne a létrehozás logika
                print("Létrehozható az új szerepkör.")
        except DatabaseError as err:
            print(f"A szerepkör-ellenőrzés sikertelen: {err}")
        ```
    """

    # type: ignore[misc]
    def __new__(cls, ip: str | bool, group_id: UUID, group_role_name: str) -> bool | None:
        """Visszaadja, hogy létezik-e a csoportban a megadott szerepkör név.

        Args:
            ip (str | bool): A hívó kliens IP címe naplózáshoz és hibakontextushoz.
                Kötelező paraméter. Bizonyos hívási útvonalakon `False` is érkezhet.
            group_id (UUID): A csoport egyedi azonosítója, amelyen belül a keresés
                történik. Kötelező paraméter.
            group_role_name (str): A keresett szerepkör neve. Kötelező paraméter.
                Nincs alapértelmezett érték.

        Returns:
            bool | None:
                - `True`, ha a szerepkör létezik a csoportban.
                - `False`, ha a szerepkör nem található.
                - `None` normál működésben nem tér vissza, csak típusjelölési
                  kompatibilitási okból szerepel.

        Raises:
            DatabaseError: Ha SQLAlchemy/adatbázis hiba történik a lekérdezés során.
                A kivétel üzenete tartalmazza a hibakörnyezetet és az eredeti hibát.
        """
        with SessionLocal() as Session:
            with Session.begin():
                try:
                    db_group_role = (
                        Session.query(group_roles_model.GroupRoles)
                        .filter(
                            group_roles_model.GroupRoles.group_id == group_id,
                            group_roles_model.GroupRoles.name == group_role_name,
                        )
                        .first()
                    )
                    if db_group_role:
                        logger.debug(
                            ip=ip,
                            e=f"Csoportszerepkör létezik: GROUP_ID:{group_id} ROLE_NAME:{group_role_name}",
                        )
                        return True
                    logger.debug(
                        ip=ip,
                        e=f"Csoportszerepkör nem található: GROUP_ID:{group_id} ROLE_NAME:{group_role_name}",
                    )
                    return False
                except SQLAlchemyError as exc:
                    raise DatabaseError(
                        ip=ip,
                        message=(
                            "Váratlan adatbázishiba történt a csoportszerepkör "
                            f"létezésének ellenőrzése során: {exc}"
                        ),
                    )
