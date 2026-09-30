from models import group_calendar_event_model


def serialize_group_calendar_event(
    db_event: group_calendar_event_model.GroupCalendarEvent,
) -> dict[str, object]:
    """A `GroupCalendarEvent` kliensbarát (`event/get`) alakja. A `start_at`/`end_at`/`until_at`/
    `original_start_at` időzóna nélküli, az esemény `timezone` mezőjében értelmezett falióra-idő."""
    return {
        "group_calendar_event_id": str(db_event.id),
        "group_calendar_id": str(db_event.calendar_id),
        "kind": db_event.kind,
        "name": db_event.name,
        "parent_id": str(db_event.parent_id) if db_event.parent_id is not None else None,
        "location": db_event.location,
        "all_day": db_event.all_day,
        "start_at": db_event.start_at.isoformat() if db_event.start_at is not None else None,
        "end_at": db_event.end_at.isoformat() if db_event.end_at is not None else None,
        "rrule": db_event.rrule,
        "until_at": db_event.until_at.isoformat() if db_event.until_at is not None else None,
        "count_n": db_event.count_n,
        "original_start_at": (
            db_event.original_start_at.isoformat()
            if db_event.original_start_at is not None
            else None
        ),
        "is_cancelled": db_event.is_cancelled,
        "is_global": db_event.is_global,
        "timezone": db_event.timezone,
    }
