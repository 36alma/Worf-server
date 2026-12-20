import datetime
from enum import Enum
from uuid import UUID

from db.session import SessionLocal
from models import group_calendar_event_model
from core import (
    BusinessRuleError,
    DatabaseError,
    DatabaseRecordError,
    RecordNotFoundError,
    ValidationError,
    logger,
)
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session


class AllowedOptions(Enum):
    SINGLE = "SINGLE"
    SERIES = "SERIES"
    EXCEPTION = "EXCEPTION"


class CreateGroupCalendarEvent:
    """Egyetlen naptáresemény (SINGLE), ismétlődő sorozat (SERIES) vagy egy sorozat
    kivételének (EXCEPTION) létrehozására szolgáló gyári osztály.

    A példányosításkor azonnal lefut a validáció és az adatbázis-művelet; az
    `__new__` a létrejött rekord azonosítóját adja vissza.

    Példa használat (SINGLE):
        ```python
        from uuid import UUID
        from services.group.utils.create import CreateGroupCalendarEvent
        from services.group.utils.create.calendar_event import AllowedOptions
        import datetime

        event_id = CreateGroupCalendarEvent(
            ip="127.0.0.1",
            calendar_id=UUID("11111111-1111-1111-1111-111111111111"),
            kind=AllowedOptions.SINGLE,
            name="Sprint planning",
            start_at=datetime.datetime(2026, 2, 3, 9, 0),
            end_at=datetime.datetime(2026, 2, 3, 10, 0),
            timezone="Europe/Budapest",
        )
        ```

    Visszatérés:
        UUID: a sikeresen létrehozott `GroupCalendarEvent` rekord azonosítója.

    Kivétel dobható ha:
        - input validáció nem teljesül → `ValidationError`
        - üzleti szabály sérül → `BusinessRuleError`
        - szülő esemény hiányzik vagy másik naptárban van → `RecordNotFoundError`
        - adatbázis integritási szabály sérül → `DatabaseRecordError`
        - egyéb adatbázis hiba történik → `DatabaseError`
    """

    def __new__(  # type: ignore[misc]
        cls,
        ip: str,
        calendar_id: UUID,
        kind: AllowedOptions | str,
        name: str | None,
        parent_id: UUID | None = None,
        location: str | None = None,
        all_day: bool | None = None,
        start_at: datetime.datetime | None = None,
        end_at: datetime.datetime | None = None,
        rrule: str | None = None,
        until_at: datetime.datetime | None = None,
        count_n: int | None = None,
        original_start_at: datetime.datetime | None = None,
        is_cancelled: bool = False,
        timezone: str | None = None,
        is_global: bool = False,
    ):
        resolved_kind = cls._normalize_kind(kind, ip)
        cls._validate_basic(ip=ip, calendar_id=calendar_id)

        with SessionLocal() as session:
            event_id: UUID | None = None
            try:
                with session.begin():
                    if resolved_kind == AllowedOptions.EXCEPTION:
                        parent_event: group_calendar_event_model.GroupCalendarEvent = cls._load_parent(
                            session=session,
                            parent_id=parent_id,
                            calendar_id=calendar_id,
                            ip=ip,
                        )
                        if name is None or not str(name).strip():
                            name = parent_event.name
                        if timezone is None or not str(timezone).strip():
                            timezone = parent_event.timezone
                        # Ha nem adtak meg all_day-t, örököljük a szülőt
                        if all_day is None:
                            all_day = parent_event.all_day

                    if timezone is None or not str(timezone).strip():
                        timezone = "Europe/Budapest"
                    if all_day is None:
                        all_day = False

                    cls._validate_kind_rules(
                        ip=ip,
                        kind=resolved_kind,
                        name=name,
                        start_at=start_at,
                        end_at=end_at,
                        rrule=rrule,
                        until_at=until_at,
                        count_n=count_n,
                        parent_id=parent_id,
                        original_start_at=original_start_at,
                        is_cancelled=is_cancelled,
                    )

                    new_event = group_calendar_event_model.GroupCalendarEvent(
                        calendar_id=calendar_id,
                        kind=resolved_kind.value,
                        name=name,  # garantáltan nem None a fenti validáció után
                        parent_id=parent_id,
                        location=location,
                        all_day=all_day,
                        start_at=start_at,
                        end_at=end_at,
                        rrule=rrule,
                        until_at=until_at,
                        count_n=count_n,
                        original_start_at=original_start_at,
                        is_cancelled=is_cancelled,
                        is_global=is_global,
                        timezone=timezone,
                    )
                    session.add(new_event)
                    # Ensure PK is populated before leaving the active session context.
                    session.flush()
                    event_id = new_event.id
            except IntegrityError as exc:
                raise DatabaseRecordError(
                    ip=ip,
                    message="Esemény létrehozása sikertelen: integritási szabály sérült.",
                    extra={"error_type": type(exc).__name__, "calendar_id": str(calendar_id), "error_message": str(exc)},
                )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message="Váratlan adatbázishiba az esemény létrehozásakor.",
                    extra={"error_type": type(exc).__name__, "calendar_id": str(calendar_id), "error_message": str(exc)},
                )

        logger.info(ip, {"kind": resolved_kind.value, "event_id": str(event_id), "calendar_id": str(calendar_id)}, "GroupCalendarEvent létrehozva.")
        return event_id

    @staticmethod
    def _normalize_kind(kind: AllowedOptions | str, ip: str) -> AllowedOptions:
        if isinstance(kind, AllowedOptions):
            return kind
        try:
            return AllowedOptions(str(kind))
        except ValueError:
            raise ValidationError(
                ip=ip,
                extra={},
                message=(
                    "Érvénytelen 'kind' érték. Használható: SINGLE, SERIES vagy EXCEPTION."
                ),
            )

    @staticmethod
    def _validate_basic(ip: str, calendar_id: UUID | None) -> None:
        if calendar_id is None:
            raise ValidationError(ip=ip, message="'calendar_id' kötelező.", extra={})

    @staticmethod
    def _validate_single(
        ip: str,
        start_at: datetime.datetime | None,
        end_at: datetime.datetime | None,
        rrule: str | None,
        until_at: datetime.datetime | None,
        count_n: int | None,
        parent_id: UUID | None,
        original_start_at: datetime.datetime | None,
        is_cancelled: bool,
    ) -> None:
        if start_at is None or end_at is None:
            raise ValidationError(
                ip=ip, extra={}, message="SINGLE eseménynél a start_at és end_at kötelező.")
        if any(val is not None for val in (rrule, until_at, count_n, parent_id, original_start_at)):
            raise BusinessRuleError(
                ip=ip,
                extra={},
                message="SINGLE eseményhez nem adható meg rrule/until_at/count_n/parent_id/original_start_at.",
            )

    @staticmethod
    def _validate_series(
        ip: str,
        start_at: datetime.datetime | None,
        end_at: datetime.datetime | None,
        rrule: str | None,
        until_at: datetime.datetime | None,
        count_n: int | None,
        parent_id: UUID | None,
        original_start_at: datetime.datetime | None,
        is_cancelled: bool,
    ) -> None:
        if start_at is None or end_at is None or rrule is None or not str(rrule).strip():
            raise ValidationError(
                ip=ip,
                extra={},
                message="SERIES eseménynél a start_at, end_at és rrule kötelező.",
            )
        if any(val is not None for val in (parent_id, original_start_at)):
            raise BusinessRuleError(
                ip=ip,
                extra={},
                message="SERIES esemény nem kaphat parent_id vagy original_start_at mezőt.",
            )

    @staticmethod
    def _validate_exception(
        ip: str,
        start_at: datetime.datetime | None,
        end_at: datetime.datetime | None,
        rrule: str | None,
        until_at: datetime.datetime | None,
        count_n: int | None,
        parent_id: UUID | None,
        original_start_at: datetime.datetime | None,
        is_cancelled: bool,
    ) -> None:
        if parent_id is None or original_start_at is None:
            raise ValidationError(
                ip=ip,
                extra={},
                message="EXCEPTION eseménynél a parent_id és original_start_at kötelező.",
            )
        if any(val is not None for val in (rrule, until_at, count_n)):
            raise BusinessRuleError(
                ip=ip,
                extra={},
                message="EXCEPTION eseményhez rrule/until_at/count_n nem adható meg.",
            )
        if not is_cancelled and (start_at is None or end_at is None):
            raise ValidationError(
                ip=ip,
                extra={},
                message=(
                    "EXCEPTION átütemezéshez add meg a start_at és end_at értékeket. "
                    "Törléshez állítsd is_cancelled=True."
                ),
            )

    _KIND_VALIDATORS = {
        AllowedOptions.SINGLE: _validate_single.__func__,
        AllowedOptions.SERIES: _validate_series.__func__,
        AllowedOptions.EXCEPTION: _validate_exception.__func__,
    }

    @staticmethod
    def _validate_kind_rules(
        ip: str,
        kind: AllowedOptions,
        name: str | None,
        start_at: datetime.datetime | None,
        end_at: datetime.datetime | None,
        rrule: str | None,
        until_at: datetime.datetime | None,
        count_n: int | None,
        parent_id: UUID | None,
        original_start_at: datetime.datetime | None,
        is_cancelled: bool,
    ) -> None:
        if name is None or not str(name).strip():
            raise ValidationError(ip=ip, message="'name' mező kötelező.", extra={})

        if start_at and end_at and start_at >= end_at:
            raise ValidationError(
                ip=ip,
                extra={},
                message="'start_at' korábbinak kell lennie, mint 'end_at'.",
            )

        validator = CreateGroupCalendarEvent._KIND_VALIDATORS.get(kind)
        if validator:
            validator(ip, start_at, end_at, rrule, until_at, count_n, parent_id, original_start_at, is_cancelled)

    @staticmethod
    def _load_parent(
        session: Session,
        parent_id: UUID | None,
        calendar_id: UUID,
        ip: str,
    ) -> group_calendar_event_model.GroupCalendarEvent:
        if parent_id is None:
            raise ValidationError(ip=ip, message="EXCEPTION eseményhez 'parent_id' kötelező.", extra={})

        parent: group_calendar_event_model.GroupCalendarEvent | None = (
            session.query(group_calendar_event_model.GroupCalendarEvent)
            .filter(group_calendar_event_model.GroupCalendarEvent.id == parent_id)
            .first()
        )

        if parent is None:
            raise RecordNotFoundError(
                ip=ip,
                extra={"parent_id": str(parent_id)},
                message="A hivatkozott esemény nem található.",
            )

        if parent.calendar_id != calendar_id:
            raise BusinessRuleError(
                ip=ip,
                extra={},
                message="Kivétel csak ugyanahhoz a naptárhoz kapcsolódhat, mint a szülő esemény.",
            )

        if parent.kind == AllowedOptions.EXCEPTION.value:
            raise BusinessRuleError(
                ip=ip,
                extra={},
                message="EXCEPTION nem épülhet másik EXCEPTION eseményre.",
            )

        return parent
