from typing import Any
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError
from db.session import SessionLocal
from models import Poll, PollOption, PollStatus, Vote, VoteParticipation
from services.poll.utils.common import load_poll, results_visible


def poll_summary(poll: Poll) -> dict[str, Any]:
    return {
        "id": poll.id,
        "group_id": poll.group_id,
        "created_by": poll.created_by,
        "question": poll.question,
        "allow_multiple": poll.allow_multiple,
        "max_choices": poll.max_choices,
        "is_anonymous": poll.is_anonymous,
        "show_results_before_close": poll.show_results_before_close,
        "status": poll.status.value,
        "closed_at": poll.closed_at,
        "created_at": poll.created_at,
    }


class PollGet:
    """Egy szavazás részletei opciókkal. Az eredmény (szavazatszámok) csak akkor kerül bele, ha látható;
    `viewer_id` megadásakor a `has_voted` is kitöltődik."""

    def __new__(  # type: ignore[misc]
        cls, ip: str, poll_id: UUID, group_id: UUID, viewer_id: UUID | None = None,
    ) -> dict[str, Any]:
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    poll = load_poll(Session, ip, poll_id, group_id)
                    options = (
                        Session.query(PollOption).filter(PollOption.poll_id == poll_id)
                        .order_by(PollOption.position.asc()).all())
                    data = poll_summary(poll)

                    counts: dict[UUID, int] | None = None
                    if results_visible(poll):
                        counts = dict(
                            Session.query(Vote.option_id, func.count(Vote.id))  # type: ignore[arg-type]
                            .filter(Vote.poll_id == poll_id).group_by(Vote.option_id).all())
                    data["options"] = [
                        {"id": o.id, "text": o.text, "position": o.position,
                         **({"votes": counts.get(o.id, 0)} if counts is not None else {})}
                        for o in options]
                    data["total_voters"] = (
                        Session.query(func.count(VoteParticipation.id))
                        .filter(VoteParticipation.poll_id == poll_id).scalar() or 0
                    ) if counts is not None else None
                    if viewer_id is not None:
                        data["has_voted"] = Session.query(VoteParticipation.id).filter(
                            VoteParticipation.poll_id == poll_id,
                            VoteParticipation.user_id == viewer_id).first() is not None
                    return data
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message=f"(POLL_ID:{poll_id}) Váratlan adatbázishiba szavazás lekérdezésekor: {exc}",
                client_message="Adatbázishiba történt a szavazás lekérdezésekor.")


class PollList:
    """Egy csoport szavazásai (legújabb elöl), opcionális státuszszűréssel."""

    def __new__(  # type: ignore[misc]
        cls, ip: str, group_id: UUID, status: PollStatus | None = None, limit: int = 50, offset: int = 0,
    ) -> list[dict[str, Any]]:
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    query = Session.query(Poll).filter(Poll.group_id == group_id)
                    if status is not None:
                        query = query.filter(Poll.status == status)
                    polls = (query.order_by(Poll.created_at.desc(), Poll.id.desc())
                             .limit(max(1, min(limit, 200))).offset(max(0, offset)).all())
                    ids = [p.id for p in polls]
                    option_counts: dict[UUID, int] = {}
                    if ids:
                        option_counts = dict(
                            Session.query(PollOption.poll_id, func.count(PollOption.id))  # type: ignore[arg-type]
                            .filter(PollOption.poll_id.in_(ids)).group_by(PollOption.poll_id).all())
                    return [{**poll_summary(p), "option_count": option_counts.get(p.id, 0)} for p in polls]
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message=f"(GROUP_ID:{group_id}) Váratlan adatbázishiba szavazások listázásakor: {exc}",
                client_message="Adatbázishiba történt a szavazások listázásakor.")
