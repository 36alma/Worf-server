from typing import Any
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError
from db.session import SessionLocal
from models import Poll, PollOption, PollStatus, Vote, VoteParticipation, user_model
from services.poll.utils.common import load_poll, results_visible
from services.user.utils.get.user_id_corver import UserID
from schemas.JSON.poll.poll import PollModel
from schemas.JSON.poll.option import Vote as VoteJson
from schemas.JSON.poll.option import PollOption as PollOptionJson

def poll_summary(poll: Poll) -> PollModel:
    return PollModel(
        id=poll.id,
        group_id=poll.group_id,
        created_by=UserID().encode(poll.created_by) if poll.created_by is not None else None,
        question=poll.question,
        allow_multiple=poll.allow_multiple,
        max_choices=poll.max_choices,
        is_anonymous=poll.is_anonymous,
        show_results_before_close=poll.show_results_before_close,
        status=PollStatus(poll.status.value),
        closed_at=poll.closed_at,
        created_at=poll.created_at
    )


class PollGet:
    """Egy szavazás részletei opciókkal. Az eredmény (szavazatszámok) csak akkor kerül bele, ha látható;
    `viewer_id` megadásakor a `has_voted` is kitöltődik."""

    def __new__(  # type: ignore[misc]
        cls, ip: str, poll_id: UUID, group_id: UUID, viewer_id: UUID | None = None,
    ) -> PollModel:
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    poll = load_poll(Session, ip, poll_id, group_id)
                    options = (
                        Session.query(PollOption).filter(PollOption.poll_id == poll_id)
                        .order_by(PollOption.position.asc()).all())
                    data = poll_summary(poll)

                    votes_by_option: dict[UUID, list[VoteJson]] | None = None
                    if results_visible(poll):
                        votes_by_option = {}
                        # Anonim vagy törölt felhasználó szavazatánál a user_id és a név nem kerül ki.
                        votes = [
                            (v, None if poll.is_anonymous or v.isuserdeleted else v.user_id)
                            for v in Session.query(Vote).filter(Vote.poll_id == poll_id).all()]
                        # A user_id titkosítva megy ki, userenként egyszer kódolva: egy válaszon belül
                        # ugyanaz a felhasználó (több opciónál is) ugyanazt a tokent kapja.
                        user_cover = UserID()
                        encoded = {uid: user_cover.encode(uid) for _, uid in votes if uid is not None}
                        names: dict[UUID, str] = {}
                        if encoded:
                            for uid, full_name, username in (
                                Session.query(user_model.User.id, user_model.User.full_name, user_model.User.username)
                                .filter(user_model.User.id.in_(list(encoded))).all()
                            ):
                                names[uid] = full_name if isinstance(full_name, str) and full_name.strip() else username
                        for v, uid in votes:
                            votes_by_option.setdefault(v.option_id, []).append(VoteJson(
                                voteid=v.id,
                                userid=encoded[uid] if uid is not None else None,
                                name=names.get(uid) if uid is not None else None,
                                isuserdeleted=v.isuserdeleted))

                    data.options = [
                        PollOptionJson(
                            id=o.id, text=o.text, position=o.position,
                            votes=(votes_by_option or {}).get(o.id, []))
                        for o in options]

                    if votes_by_option is not None:
                        data.total_voters = (
                            Session.query(func.count(VoteParticipation.id))
                            .filter(VoteParticipation.poll_id == poll_id).scalar() or 0)

                    if viewer_id is not None:
                        data.has_voted = Session.query(VoteParticipation.id).filter(
                            VoteParticipation.poll_id == poll_id,
                            VoteParticipation.user_id == viewer_id).first() is not None

                    return data
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message="Váratlan adatbázishiba szavazás lekérdezésekor.",
                extra={"error_type": type(exc).__name__, "poll_id": str(poll_id), "error_message": str(exc)},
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
                    return [{**poll_summary(p).model_dump(exclude={"options", "total_voters", "has_voted"}), "option_count": option_counts.get(p.id, 0)} for p in polls]
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message="Váratlan adatbázishiba szavazások listázásakor.",
                extra={"error_type": type(exc).__name__, "group_id": str(group_id), "error_message": str(exc)},
                client_message="Adatbázishiba történt a szavazások listázásakor.")
