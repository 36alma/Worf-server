from uuid import UUID

from sqlalchemy.orm import Session

from core import RecordNotFoundError
from models import Poll, PollStatus

MAX_QUESTION_LENGTH = 500
MAX_OPTION_LENGTH = 255
MIN_OPTIONS_TO_ACTIVATE = 2


def load_poll(session: Session, ip: str, poll_id: UUID, group_id: UUID, *, lock: bool = False) -> Poll:
    """A szavazás betöltése a csoportján belül; `lock=True` esetén sorzárral (státuszváltás/törlés ellen)."""
    query = session.query(Poll).filter(Poll.id == poll_id, Poll.group_id == group_id)
    if lock:
        query = query.with_for_update()
    poll = query.first()
    if poll is None:
        raise RecordNotFoundError(
            ip=ip, message="A szavazás nem található ebben a csoportban.", extra={"poll_id": str(poll_id), "group_id": str(group_id)},
            client_message="A szavazás nem található.")
    return poll


def results_visible(poll: Poll) -> bool:
    """Az eredmény csak lezárás után látszik, vagy ha a szavazás megengedi korábban is."""
    return poll.status == PollStatus.CLOSED or (
        poll.status == PollStatus.ACTIVE and poll.show_results_before_close)
