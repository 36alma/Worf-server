from uuid import UUID
from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, UserNotFoundError
from db.session import SessionLocal
from models import user_model
from schemas.JSON import UserAllParameterSchemas
from services.group.utils.get import GetGroupName, GroupID
from services.group.utils.get.member.group_member_all_group_from_user_id import GetGroupMemberAllGroupFromUserID
from services.role.roleid import RoleID
from services.user.utils.get.user_id_corver import UserID


class GetUserAllParameter:
    """
    Egy felhasználó teljes profiljának és csoporttagsági összesítésének lekérdezése.

    Ez az osztály egy factory-szerű lekérdező: példányosítás helyett közvetlen
    meghívva (`GetUserAllParameter(user_id=...)`) egy `UserAllParameterSchemas`
    objektumot ad vissza.

    Mikor és miért használjuk:
    - Amikor egy helyen kell visszakapni a felhasználó alap adatait és a
      csoporttagságait.
    - API végpontokban, ahol profil és csoport információ együtt szükséges.
    - Egységes hiba- és adatbázis-kezeléshez.

    Milyen problémát old meg:
    - Összefűzi a felhasználó rekordot és a csoporttagságokat egyetlen
      válaszobjektumba.
    - A csoportazonosítókat külső publikálásra kódolt formában adja vissza.
    - Domain specifikus kivételeket használ a jobb hibakezeléshez.
    """
    def __new__(cls, user_id: UUID, ip: str | bool = False) -> UserAllParameterSchemas:  # type: ignore[misc]
        """
        Felhasználó teljes paraméterkészletének lekérdezése.

        Args:
            user_id (UUID): Kötelező. A lekérdezendő felhasználó azonosítója.
            ip (str | bool, optional): Opcionális hívási kontextus hibalogoláshoz.
                Alapértelmezett: False.

        Returns:
            UserAllParameterSchemas:
                A felhasználó és csoport adatait tartalmazó sémaobjektum.
                A `group_in_user` mező elemei kódolt csoportazonosítót és
                csoportnevet tartalmaznak.

        Raises:
            UserNotFoundError: Ha a megadott `user_id`-hoz nem tartozik felhasználó.
            GroupNotFound: Ha egy csoportazonosítóhoz nem található csoport.
            ValidationError: Ha a csoportazonosító kódolása/dekódolása hibás.
            DatabaseError: Váratlan SQLAlchemy adatbázishiba esetén.

        Example:
            >>> from uuid import UUID
            >>> result = GetUserAllParameter(
            ...     user_id=UUID("00000000-0000-0000-0000-000000000001"),
            ...     ip="127.0.0.1"
            ... )
            >>> result.username
            'alice'
        """
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_user = Session.query(
                        user_model.User).filter(
                        user_model.User.id == user_id).first()
                    if not db_user:
                        raise UserNotFoundError(
                            ip=ip,
                            message="A felhasznalo nem talalhato.",
                            extra={"user_id": str(user_id)},
                        )
                    groups_in_user: list[dict[str, str]] = []
                    user_groups_id = GetGroupMemberAllGroupFromUserID(
                        ip=ip,
                        user_id=user_id,
                        raise_if_empty=False,
                    )
                    for group_member in user_groups_id:
                        group_id = group_member
                        en_group_id = GroupID().encode(group_id)
                        group_name = GetGroupName(ip=ip, group_id=group_id)
                        if group_name:
                            groups_in_user.append(
                                {
                                    "group_id": en_group_id,
                                    "group_name": group_name,
                                }
                            )
                        else:
                            continue
                    en_user_id = UserID().encode(db_user.id)
                    return UserAllParameterSchemas(
                        id=en_user_id,
                        username=db_user.username,
                        email=db_user.email,
                        is_active=db_user.is_active,
                        role_id=RoleID().encode(db_user.role_id) if db_user.role_id else "",
                        telegram_id=db_user.telegram_id,
                        is_2fa_enable=db_user.is_2fa_enable,
                        totp_type=db_user.totp_type,
                        email_verified=db_user.email_verified,
                        created_at=db_user.created_at,
                        full_name=db_user.full_name,
                        last_login=db_user.last_login,
                        modified_at=db_user.modified_at,
                        totp_secret=db_user.totp_secret,
                        totp_enable_at=db_user.totp_enable_at,
                        email_verified_at=db_user.email_verified_at,
                        group_member_number=len(user_groups_id),
                        group_in_user=groups_in_user,
                    )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        "Varatlan adatbazishiba tortent a felhasznalo "
                        "parametereinek lekerdezese soran"
                    ),
                    extra={"error_type": type(exc).__name__, "user_id": str(user_id), "error_message": str(exc)},
                )
