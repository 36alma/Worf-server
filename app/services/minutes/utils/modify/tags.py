from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session as OrmSession

from core import DatabaseError, RecordNotFoundError, ValidationError
from db.session import SessionLocal
from models import meeting_minutes_history_model, meeting_minutes_tag_model
from services.minutes.utils.audit import MinutesHistoryRow
from services.minutes.utils.error_codes import MinutesErrorCode
from services.minutes.utils.guards import get_live_minutes

MAX_TAGS_PER_MINUTES = 10
MAX_TAG_LENGTH = 50

_Tag = meeting_minutes_tag_model.MeetingMinutesTag


def NormalizeTag(ip: str, raw_tag: str) -> tuple[str, str]:
    """(megjelenített név, casefold-olt kulcs). A felesleges szóközök összevonódnak."""
    name = " ".join(raw_tag.split())
    key = name.casefold()
    if not name or not name.isprintable() or len(name) > MAX_TAG_LENGTH or len(key) > MAX_TAG_LENGTH:
        raise ValidationError(
            ip=ip,
            message=f"Érvénytelen címke (üres, nem nyomtatható vagy több mint {MAX_TAG_LENGTH} karakter).",
            extra={},
            client_message=MinutesErrorCode.TAG_INVALID,
        )
    return name, key


def _normalize_unique(ip: str, tags: list[str]) -> dict[str, str]:
    """{kulcs: név}, a beküldés sorrendjében, duplikáció nélkül."""
    normalized: dict[str, str] = {}
    for raw_tag in tags:
        name, key = NormalizeTag(ip, raw_tag)
        normalized.setdefault(key, name)
    return normalized


def _current_tags(Session: OrmSession, minutes_id: UUID) -> list[_Tag]:
    return Session.query(_Tag).filter(_Tag.minutes_id == minutes_id).order_by(_Tag.name_key).all()


def _tags_value(names: list[str]) -> str:
    return "tags=" + ", ".join(sorted(names, key=str.casefold))


def AddMeetingMinutesTags(
    ip: str,
    minutes_id: UUID,
    group_id: UUID,
    tags: list[str],
    actor_user_id: UUID | None,
    record_history: bool = True,
) -> list[str]:
    """Címkék hozzáadása (idempotens: a már meglévő címke kimarad). Az új állapot címkelistáját adja vissza.

    Címkézni státusztól függetlenül lehet (metaadat), de kukába tett jegyzőkönyvet nem."""
    wanted = _normalize_unique(ip, tags)
    try:
        with SessionLocal() as Session:
            with Session.begin():
                db_minutes = get_live_minutes(Session, ip, minutes_id)
                if db_minutes.group_id != group_id:
                    raise RecordNotFoundError(
                        ip=ip, message="A jegyzőkönyv nem található.", extra={"minutes_id": str(minutes_id), "group_id": str(group_id)})
                existing = _current_tags(Session, minutes_id)
                existing_keys = {tag.name_key for tag in existing}
                new_items = {key: name for key, name in wanted.items() if key not in existing_keys}
                if len(existing) + len(new_items) > MAX_TAGS_PER_MINUTES:
                    raise ValidationError(
                        ip=ip,
                        message=(
                            "Egy jegyzőkönyvre legfeljebb "
                            f"{MAX_TAGS_PER_MINUTES} címke vehető fel."
                        ),
                        extra={"minutes_id": str(minutes_id)},
                        client_message=MinutesErrorCode.TAG_LIMIT_REACHED,
                    )
                before = [tag.name for tag in existing]
                for key, name in new_items.items():
                    Session.add(_Tag(
                        minutes_id=minutes_id, group_id=group_id, name=name, name_key=key,
                        created_by_id=actor_user_id))
                after = before + list(new_items.values())
                if new_items and record_history:
                    Session.add(MinutesHistoryRow(
                        db_minutes,
                        meeting_minutes_history_model.MeetingMinutesHistoryActionType.FIELD_CHANGED,
                        actor_user_id,
                        old_value=_tags_value(before),
                        new_value=_tags_value(after),
                    ))
                return sorted(after, key=str.casefold)
    except SQLAlchemyError as exc:
        raise DatabaseError(
            ip=ip, message="Váratlan adatbázishiba címke hozzáadásakor.", extra={"error_type": type(exc).__name__, "minutes_id": str(minutes_id), "error_message": str(exc)})


def RemoveMeetingMinutesTags(
    ip: str,
    minutes_id: UUID,
    group_id: UUID,
    tags: list[str],
    actor_user_id: UUID | None,
) -> list[str]:
    """Címkék eltávolítása (idempotens: a nem létező címke kimarad). Az új állapot címkelistáját adja vissza."""
    keys = set(_normalize_unique(ip, tags))
    try:
        with SessionLocal() as Session:
            with Session.begin():
                db_minutes = get_live_minutes(Session, ip, minutes_id)
                if db_minutes.group_id != group_id:
                    raise RecordNotFoundError(
                        ip=ip, message="A jegyzőkönyv nem található.", extra={"minutes_id": str(minutes_id), "group_id": str(group_id)})
                existing = _current_tags(Session, minutes_id)
                removed = [tag for tag in existing if tag.name_key in keys]
                for tag in removed:
                    Session.delete(tag)
                remaining = [tag.name for tag in existing if tag.name_key not in keys]
                if removed:
                    Session.add(MinutesHistoryRow(
                        db_minutes,
                        meeting_minutes_history_model.MeetingMinutesHistoryActionType.FIELD_CHANGED,
                        actor_user_id,
                        old_value=_tags_value([tag.name for tag in existing]),
                        new_value=_tags_value(remaining),
                    ))
                return sorted(remaining, key=str.casefold)
    except SQLAlchemyError as exc:
        raise DatabaseError(
            ip=ip, message="Váratlan adatbázishiba címke eltávolításakor.", extra={"error_type": type(exc).__name__, "minutes_id": str(minutes_id), "error_message": str(exc)})
