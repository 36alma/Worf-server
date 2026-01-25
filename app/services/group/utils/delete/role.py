from uuid import UUID
from db.session import SessionLocal
from models import group_roles_model
from core import RecordNotFoundError, DatabaseRecordError, DatabaseError
from sqlalchemy.exc import IntegrityError, SQLAlchemyError


class DeleteGroupRole:
    """
    Egyetlen csoportszerep törléséért felelős segédosztály.

    Ezt az osztályt akkor használjuk, amikor egy meglévő csoporthoz
    tartozó szerepet (permission/profil) végleg el kell távolítani
    az adatbázisból. A folyamat biztonságosan, tranzakcióban fut,
    egyedi hibákkal jelzi, ha a rekord nem található vagy az
    adatbázis-konstraint sérül.

    Csoportszerep törlésének végrehajtása.

        Args:
            ip (str): A kérés indítójának IP címe, a hibalogok kiegészítéséhez.
            group_role_id (UUID): A törlendő csoportszerep azonosítója.

        Returns:
            bool: `True`, ha a csoportszerep létezett és sikeresen törlődött.

        Raises:
            RecordNotFoundError: Ha a megadott `group_role_id` nem létezik.
            DatabaseRecordError: Integritási sértés esetén (pl. hivatkozási kapcsolat).
            DatabaseError: Egyéb, nem várt SQLAlchemy vagy adatbázis hiba esetén.

        Example:
            >>> try:
            ...     DeleteGroupRole(ip="192.0.2.10", group_role_id=some_uuid)
            ... except RecordNotFoundError as exc:
            ...     handle_not_found(exc)
            ... except DatabaseRecordError as exc:
            ...     handle_integrity_issue(exc)
            ... except DatabaseError as exc:
            ...     handle_generic_db_error(exc)
    """

    def __new__(cls, ip: str, group_role_id: UUID) -> bool:
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_group_role = (
                        Session.query(group_roles_model.GroupRoles)
                        .filter(group_roles_model.GroupRoles.id == group_role_id)
                        .first()
                    )
                    if db_group_role:
                        Session.delete(db_group_role)
                        return True
                    else:
                        raise RecordNotFoundError(
                            ip=ip,
                            message=f"(GROUP_ROLE_ID:{group_role_id}) Csoportszerep nem található.",
                        )
            except IntegrityError as exc:
                raise DatabaseRecordError(
                    ip=ip,
                    message=(
                        f"(GROUP_ROLE_ID:{group_role_id}) A csoportszerep törlése sikertelen: "
                        f"integritási szabály sérült. Részletek: {exc}"
                    ),
                )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(GROUP_ROLE_ID:{group_role_id}) Váratlan adatbázishiba a csoportszerep törlésekor: {exc}"
                    ),
                )
