import datetime
from enum import Enum
from uuid import UUID

from db.session import SessionLocal
from models import event_rsvp_model
from core import (
    DatabaseError,
    DatabaseRecordError,
    ValidationError,
    logger,
)
from sqlalchemy.exc import IntegrityError, SQLAlchemyError


class AllowedRsvpStatus(Enum):
    GOING = "GOING"
    NOT_GOING = "NOT_GOING"
    MAYBE = "MAYBE"


class SetEventRsvp:
    """Sajat RSVP valasz beallitasa egy esemenyre (upsert: user+event parosonkent egy sor).

    Ha a felhasznalonak mar van RSVP sora az esemenyre, a statuszat frissiti es
    beallitja a `modified_at` mezot; kulonben uj sort hoz letre.

    Visszateres:
        UUID: a letrehozott vagy frissitett `EventRsvp` rekord azonositoja.

    Kivetel dobhato ha:
        - a `status` erteke nem GOING/NOT_GOING/MAYBE -> `ValidationError`
        - adatbazis integritasi szabaly serul -> `DatabaseRecordError`
        - egyeb adatbazis hiba tortenik -> `DatabaseError`
    """

    def __new__(  # type: ignore[misc]
        cls,
        ip: str,
        event_id: UUID,
        user_id: UUID,
        status: AllowedRsvpStatus | str,
    ) -> UUID:
        resolved_status = cls._normalize_status(status, ip)

        with SessionLocal() as session:
            rsvp_id: UUID | None = None
            try:
                with session.begin():
                    db_rsvp = (
                        session.query(event_rsvp_model.EventRsvp)
                        .filter(
                            event_rsvp_model.EventRsvp.event_id == event_id,
                            event_rsvp_model.EventRsvp.user_id == user_id,
                        )
                        .first()
                    )
                    if db_rsvp is not None:
                        db_rsvp.status = resolved_status.value
                        db_rsvp.modified_at = datetime.datetime.now(datetime.timezone.utc)
                        session.flush()
                        rsvp_id = db_rsvp.id
                    else:
                        new_rsvp = event_rsvp_model.EventRsvp(
                            event_id=event_id,
                            user_id=user_id,
                            status=resolved_status.value,
                        )
                        session.add(new_rsvp)
                        session.flush()
                        rsvp_id = new_rsvp.id
            except IntegrityError as exc:
                raise DatabaseRecordError(
                    ip=ip,
                    message="RSVP mentese sikertelen: integritasi szabaly serult.",
                    extra={"error_type": type(exc).__name__, "event_id": str(event_id), "user_id": str(user_id), "error_message": str(exc)},
                )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message="Varatlan adatbazishiba az RSVP mentese soran.",
                    extra={"error_type": type(exc).__name__, "event_id": str(event_id), "user_id": str(user_id), "error_message": str(exc)},
                )

        logger.info(ip, {"status": resolved_status.value, "rsvp_id": str(rsvp_id), "event_id": str(event_id), "user_id": str(user_id)}, "EventRsvp mentve.")
        return rsvp_id

    @staticmethod
    def _normalize_status(status: AllowedRsvpStatus | str, ip: str) -> AllowedRsvpStatus:
        if isinstance(status, AllowedRsvpStatus):
            return status
        try:
            return AllowedRsvpStatus(str(status))
        except ValueError:
            raise ValidationError(
                ip=ip,
                message="Ervenytelen 'status' ertek. Hasznalhato: GOING, NOT_GOING vagy MAYBE.",
                extra={},
            )
