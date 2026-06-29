from uuid import UUID
from services.group.utils.get.member.group_member_all_from_group_id import GetGroupMemberAllFromGroupID


class GetGroupMemberLenFromGroupID():
    """
    Visszaadja egy csoport tagjainak számát.

    Meghívás példa:
        >>> from uuid import UUID
        >>> member_count = GetGroupMemberLenFromGroupID(
        ...     ip="127.0.0.1",
        ...     group_id=UUID("00000000-0000-0000-0000-000000000001"),
        ... )

    Paraméterek:
        ip (str): A hívó IP címe naplózáshoz és hibakezeléshez.
        group_id (UUID): A vizsgált csoport azonosítója.

    Visszatérési érték:
        int: A csoporthoz tartozó tagok száma.

    Dobható kivételek:
        RecordNotFoundError: Ha a csoporthoz nem tartozik egyetlen tag sem.
        DatabaseError: Váratlan adatbázishiba esetén az al-lekérdezésben.
    """
    def __new__(cls, ip: str, group_id: UUID) -> int:  # type: ignore[misc]
        group_members = GetGroupMemberAllFromGroupID(ip=ip, group_id=group_id)
        return len(group_members)
