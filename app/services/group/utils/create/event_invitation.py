import datetime
from uuid import UUID

from db.session import SessionLocal
from models import event_invitation_model
from core import (
    BusinessRuleError,
    DatabaseError,
    DatabaseRecordError,
    logger,
)
from sqlalchemy.exc import IntegrityError, SQLAlchemyError


class CreateEventInvitation:
    """Egy csoporttag felkerese egy esemenyre.

    Ha az adott (event_id, invited_user_id) parosra mar letezik PENDING vagy
    ACCEPTED allapotu felkeres, a muvelet visszautasitasra kerul. DECLINED
    felkeres eseten a meglevo sor PENDING-re all vissza (ujrameghivas).

    Visszateres:
        UUID: a letrehozott `EventInvitation` rekord azonositoja.

    Kivetel dobhato ha:
        - mar letezik aktiv (PENDING/ACCEPTED) felkeres -> `BusinessRuleError`
        - adatbazis integritasi szabaly serul -> `DatabaseRecordError`
        - egyeb adatbazis hiba tortenik -> `DatabaseError`
    """

    def __new__(  # type: ignore[misc]
        cls,
        ip: str,
        event_id: UUID,
        invited_user_id: UUID,
        invited_by_user_id: UUID,
    ) -> UUID:
        with SessionLocal() as session:
            invitation_id: UUID | None = None
            try:
                with session.begin():
                    existing = (
                        session.query(event_invitation_model.EventInvitation)
                        .filter(
                            event_invitation_model.EventInvitation.event_id == event_id,
                            event_invitation_model.EventInvitation.invited_user_id == invited_user_id,
                        )
                        .first()
                    )
                    if existing is not None and existing.status in ("PENDING", "ACCEPTED"):
                        raise BusinessRuleError(
                            ip=ip,
                            message="Mar letezik aktiv felkeres ehhez a felhasznalohoz.",
                            extra={"event_id": str(event_id), "invited_user_id": str(invited_user_id)},
                        )
                    if existing is not None:
                        # Elutasitott felkeres ujrakuldese: az (event, user) par egyedi,
                        # ezert uj sor helyett a regit allitjuk vissza PENDING-re.
                        existing.status = "PENDING"
                        existing.invited_by_user_id = invited_by_user_id
                        existing.created_at = datetime.datetime.now(datetime.timezone.utc)
                        existing.responded_at = None
                        session.flush()
                        invitation_id = existing.id
                    else:
                        new_invitation = event_invitation_model.EventInvitation(
                            event_id=event_id,
                            invited_user_id=invited_user_id,
                            invited_by_user_id=invited_by_user_id,
                        )
                        session.add(new_invitation)
                        session.flush()
                        invitation_id = new_invitation.id
            except IntegrityError as exc:
                raise DatabaseRecordError(
                    ip=ip,
                    message="Felkeres letrehozasa sikertelen: integritasi szabaly serult.",
                    extra={"error_type": type(exc).__name__, "event_id": str(event_id), "invited_user_id": str(invited_user_id), "error_message": str(exc)},
                )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message="Varatlan adatbazishiba a felkeres letrehozasa soran.",
                    extra={"error_type": type(exc).__name__, "event_id": str(event_id), "invited_user_id": str(invited_user_id), "error_message": str(exc)},
                )

        logger.info(ip, {"invitation_id": str(invitation_id), "event_id": str(event_id), "invited_user_id": str(invited_user_id), "invited_by_user_id": str(invited_by_user_id)}, "EventInvitation letrehozva.")
        return invitation_id
