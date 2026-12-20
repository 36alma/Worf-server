from uuid import UUID

from sqlalchemy import or_
from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError
from db.session import SessionLocal
from models import group_members_models, user_model


class SearchGroupUsers:
    """Csoporttagok részleges név/felhasználónév alapú keresése a jegyzőkönyv
    napirendi pont rich text szerkesztőjének `@mention` autocomplete-jéhez.

    Csak a megadott csoport tagjai között keres - nem appszintű felhasználó-kereső.
    """
    def __new__(  # type: ignore[misc]
        cls, ip: str, group_id: UUID, query: str, limit: int = 10,
    ) -> list[tuple[UUID, str, str | None]]:
        cleaned = query.strip()
        if not cleaned:
            return []
        pattern = f"%{cleaned}%"
        capped_limit = max(1, min(limit, 25))
        try:
            with SessionLocal() as Session:
                rows = (
                    Session.query(
                        user_model.User.id, user_model.User.username, user_model.User.full_name)
                    .join(
                        group_members_models.GroupMembers,
                        group_members_models.GroupMembers.user_id == user_model.User.id,
                    )
                    .filter(
                        group_members_models.GroupMembers.group_id == group_id,
                        or_(
                            user_model.User.username.ilike(pattern),
                            user_model.User.full_name.ilike(pattern),
                        ),
                    )
                    .order_by(user_model.User.username)
                    .limit(capped_limit)
                    .all()
                )
                return [(row.id, row.username, row.full_name) for row in rows]
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message="Hiba a felhasználó-keresés közben.",
                extra={"error_type": type(exc).__name__, "group_id": str(group_id), "error_message": str(exc)})
