import datetime
from enum import Enum
from uuid import UUID

from db.session import SessionLocal
from models import event_invitation_model
from core import (
    BusinessRuleError,
    DatabaseError,
    RecordNotFoundError,
    ValidationError,
    logger,
)
from sqlalchemy.exc import SQLAlchemyError


class AllowedInvitationResponse(Enum):
    ACCEPTED = "ACCEPTED"
    DECLINED = "DECLINED"


class RespondEventInvitation:
    """A felkert felhasznalo valasza egy `EventInvitation`-re (elfogadas/elutasitas).

    Csak PENDING allapotu felkeresre hivhato; mar megvalaszolt felkeresre ujra
    hivva hibat dob. Az elfogadashoz tartozo `event_rsvp` sor letrehozasa nem
    ennek a hivasnak a felelossege - azt a facade (`Group.respondeventinvitation`)
    vegzi el a valasz utan, hogy a ket domain (felkeres vs. RSVP) osszefonasa
    egy helyen, athataroan legyen kezelve.

    Visszateres:
        UUID: a megvalaszolt `EventInvitation` rekord azonositoja.

    Kivetel dobhato ha:
        - a `status` erteke nem ACCEPTED/DECLINED -> `ValidationError`
        - a felkeres nem talalhato -> `RecordNotFoundError`
        - a felkeres mar megvalaszolt -> `BusinessRuleError`
        - egyeb adatbazis hiba tortenik -> `DatabaseError`
    """

    def __new__(  # type: ignore[misc]
        cls,
        ip: str,
        event_id: UUID,
        invited_user_id: UUID,
        status: AllowedInvitationResponse | str,
    ) -> UUID:
        resolved_status = cls._normalize_status(status, ip)

        with SessionLocal() as session:
            invitation_id: UUID | None = None
            try:
                with session.begin():
                    # Sorzár: két párhuzamos válasz (dupla kattintás, REST + inbox egyszerre) közül csak az
                    # első látja PENDING-nek, a második 409-et kap.
                    db_invitation = (
                        session.query(event_invitation_model.EventInvitation)
                        .filter(
                            event_invitation_model.EventInvitation.event_id == event_id,
                            event_invitation_model.EventInvitation.invited_user_id == invited_user_id,
                        )
                        .with_for_update()
                        .first()
                    )
                    if db_invitation is None:
                        raise RecordNotFoundError(
                            ip=ip,
                            message=(
                                f"(EVENT_ID:{event_id} INVITED_USER_ID:{invited_user_id}) "
                                "Felkeres nem talalhato."
                            ),
                        )
                    if db_invitation.status != "PENDING":
                        raise BusinessRuleError(
                            ip=ip,
                            message=(
                                f"(EVENT_ID:{event_id} INVITED_USER_ID:{invited_user_id}) "
                                f"A felkeres mar megvalaszolt allapotu: {db_invitation.status}."
                            ),
                        )

                    db_invitation.status = resolved_status.value
                    db_invitation.responded_at = datetime.datetime.now(datetime.timezone.utc)
                    session.flush()
                    invitation_id = db_invitation.id
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(EVENT_ID:{event_id} INVITED_USER_ID:{invited_user_id}) "
                        f"Varatlan adatbazishiba a felkeres megvalaszolasa soran: {exc}"
                    ),
                )

        logger.info(
            ip=ip,
            e=(
                f"EventInvitation megvalaszolva (ID:{invitation_id}, EVENT:{event_id}, "
                f"INVITED:{invited_user_id}, STATUS:{resolved_status.value})"
            ),
        )
        return invitation_id

    @staticmethod
    def _normalize_status(
        status: AllowedInvitationResponse | str, ip: str,
    ) -> AllowedInvitationResponse:
        if isinstance(status, AllowedInvitationResponse):
            return status
        try:
            return AllowedInvitationResponse(str(status))
        except ValueError:
            raise ValidationError(
                ip=ip,
                message="Ervenytelen 'status' ertek. Hasznalhato: ACCEPTED vagy DECLINED.",
            )
