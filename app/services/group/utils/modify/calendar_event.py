import datetime
from uuid import UUID

from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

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
from services.group.utils.create.calendar_event import AllowedOptions


class ModifyGroupCalendarEvent:
    """
    Csoport naptári esemény módosítását végző segédosztály.

    A példányosítás (közvetlen meghívás) azonnal tranzakcióban frissíti a
    `GroupCalendarEvent` rekordot a megadott mezőkkel, a hiányzó értékeket a
    meglévő adatokkal tölti ki, majd visszatér a végrehajtott változtatások
    összefoglalójával.

    Használati példa:
        from uuid import UUID
        import datetime
        ModifyGroupCalendarEvent(
            ip="203.0.113.5",
            group_calendar_event_id=UUID("11111111-2222-3333-4444-555555555555"),
            name="Sprint tervezés",
            start_at=datetime.datetime(2026, 2, 3, 9, 0),
            end_at=datetime.datetime(2026, 2, 3, 10, 0),
            timezone="Europe/Budapest",
        )

    Paraméterek:
        ip: Kliens IP cím a naplózáshoz és hibákhoz.
        group_calendar_event_id: A módosítandó GroupCalendarEvent rekord azonosítója.
        calendar_id: Új naptár azonosító; None esetén marad a jelenlegi.
        kind: SINGLE | SERIES | EXCEPTION vagy AllowedOptions érték.
        name: Esemény neve.
        parent_id: Szülő esemény (EXCEPTION esetén kötelező).
        location: Helyszín.
        all_day: Egész napos jelző.
        start_at, end_at: Kezdés és befejezés időpontja (SINGLE/SERIES esetén kötelező).
        rrule: Ismétlődés szabály (SERIES esetén kötelező).
        until_at, count_n: Ismétlődés végpontjai (SERIES esetén opcionális).
        original_start_at: Szülő esemény eredeti kezdete (EXCEPTION esetén kötelező).
        is_cancelled: Kivétel törlésének jelzése.
        timezone: IANA időzóna string.


    Visszatérés:
        - str: Leíró szöveg a megtörtént módosításokról.
        - None: Ha egy mező sem változott.

    Kivétel:
        - RecordNotFoundError: a megadott esemény vagy szülő esemény nem létezik.
        - ValidationError: kötelező mezők hiánya vagy időpontok érvénytelensége.
        - BusinessRuleError: üzleti szabály sérül (pl. SERIES/EXCEPTION mezők összeférhetetlensége).
        - DatabaseRecordError: adatbázis integritási hiba módosítás közben.
        - DatabaseError: egyéb váratlan SQLAlchemy-adatbázishiba.
    """

    def __new__(  # type: ignore[misc]
        cls,
        ip: str,
        group_calendar_event_id: UUID,
        calendar_id: UUID | None = None,
        kind: AllowedOptions | str | None = None,
        name: str | None = None,
        parent_id: UUID | None = None,
        location: str | None = None,
        all_day: bool | None = None,
        start_at: datetime.datetime | None = None,
        end_at: datetime.datetime | None = None,
        rrule: str | None = None,
        until_at: datetime.datetime | None = None,
        count_n: int | None = None,
        original_start_at: datetime.datetime | None = None,
        is_cancelled: bool | None = None,
        is_global: bool | None = None,
        timezone: str | None = None,
    ):
        with SessionLocal() as session:
            updates: list[str] = []

            try:
                with session.begin():
                    db_event = (
                        session.query(group_calendar_event_model.GroupCalendarEvent)
                        .filter(group_calendar_event_model.GroupCalendarEvent.id == group_calendar_event_id)
                        .first()
                    )

                    if db_event is None:
                        raise RecordNotFoundError(
                            ip=ip,
                            message=(
                                f"(GROUP_CALENDAR_EVENT_ID:{group_calendar_event_id}) "
                                "Naptáresemény nem található a módosításhoz."
                            ),
                        )

                    # Alapértékek az aktuális rekordból
                    new_calendar_id = calendar_id if calendar_id is not None else db_event.calendar_id
                    resolved_kind = cls._normalize_kind(
                        kind if kind is not None else db_event.kind, ip)
                    name_value = name if name is not None else db_event.name
                    parent_value = parent_id if parent_id is not None else db_event.parent_id
                    location_value = location if location is not None else db_event.location
                    all_day_value = all_day if all_day is not None else db_event.all_day
                    start_value = start_at if start_at is not None else db_event.start_at
                    end_value = end_at if end_at is not None else db_event.end_at
                    rrule_value = rrule if rrule is not None else db_event.rrule
                    until_value = until_at if until_at is not None else db_event.until_at
                    count_value = count_n if count_n is not None else db_event.count_n
                    original_start_value = (
                        original_start_at if original_start_at is not None else db_event.original_start_at
                    )
                    is_cancelled_value = is_cancelled if is_cancelled is not None else db_event.is_cancelled
                    is_global_value = is_global if is_global is not None else db_event.is_global
                    timezone_value = timezone if timezone is not None else db_event.timezone

                    cls._validate_basic(ip=ip, calendar_id=new_calendar_id)

                    if resolved_kind == AllowedOptions.EXCEPTION:
                        cls._load_parent(
                            session=session,
                            parent_id=parent_value,
                            calendar_id=new_calendar_id,
                            ip=ip,
                        )

                    cls._validate_kind_rules(
                        ip=ip,
                        kind=resolved_kind,
                        name=name_value,
                        start_at=start_value,
                        end_at=end_value,
                        rrule=rrule_value,
                        until_at=until_value,
                        count_n=count_value,
                        parent_id=parent_value,
                        original_start_at=original_start_value,
                        is_cancelled=is_cancelled_value,
                    )

                    if db_event.calendar_id != new_calendar_id:
                        db_event.calendar_id = new_calendar_id
                        updates.append(f"Naptár módosítva: {new_calendar_id}")

                    if db_event.kind != resolved_kind.value:
                        db_event.kind = resolved_kind.value
                        updates.append(f"Esemény típusa módosítva: {resolved_kind.value}")

                    if name is not None and db_event.name != name_value:
                        db_event.name = name_value
                        updates.append(f"Esemény név módosítva: {name_value}")

                    if parent_id is not None or resolved_kind == AllowedOptions.EXCEPTION:
                        db_event.parent_id = parent_value

                    if location is not None and db_event.location != location_value:
                        db_event.location = location_value
                        updates.append(f"Helyszín módosítva: {location_value}")

                    if all_day is not None and db_event.all_day != all_day_value:
                        db_event.all_day = all_day_value
                        updates.append(f"Egész napos jelző módosítva: {all_day_value}")

                    if start_at is not None or resolved_kind == AllowedOptions.EXCEPTION:
                        db_event.start_at = start_value

                    if end_at is not None or resolved_kind == AllowedOptions.EXCEPTION:
                        db_event.end_at = end_value

                    if rrule is not None or resolved_kind == AllowedOptions.SERIES:
                        db_event.rrule = rrule_value

                    if until_at is not None or resolved_kind == AllowedOptions.SERIES:
                        db_event.until_at = until_value

                    if count_n is not None or resolved_kind == AllowedOptions.SERIES:
                        db_event.count_n = count_value

                    if original_start_at is not None or resolved_kind == AllowedOptions.EXCEPTION:
                        db_event.original_start_at = original_start_value

                    if is_cancelled is not None and db_event.is_cancelled != is_cancelled_value:
                        db_event.is_cancelled = is_cancelled_value
                        updates.append(
                            f"Esemény státusz módosítva: {
                                'törölt' if is_cancelled_value else 'aktív'}"
                        )

                    if is_global is not None and db_event.is_global != is_global_value:
                        db_event.is_global = is_global_value
                        updates.append(
                            f"Esemény láthatóság módosítva: {
                                'globális' if is_global_value else 'normál'}"
                        )

                    if timezone is not None and db_event.timezone != timezone_value:
                        db_event.timezone = timezone_value
                        updates.append(f"Időzóna módosítva: {timezone_value}")
                    if updates:
                        logger.info(
                            ip=ip,
                            e=(
                                f"GroupCalendarEvent módosítva "
                                f"(ID:{
                                    db_event.id}, KIND:{
                                    resolved_kind.value}, CALENDAR:{new_calendar_id})"
                            ),
                        )

                if len(updates) == 1:
                    return updates[0]
                if len(updates) > 1:
                    return " és ".join(updates)
                return None

            except IntegrityError as exc:
                raise DatabaseRecordError(
                    ip=ip,
                    message=(
                        f"(GROUP_CALENDAR_EVENT_ID:{group_calendar_event_id}) "
                        f"Esemény módosítása sikertelen: integritási szabály sérült. Részletek: {exc}"
                    ),
                )
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message=(
                        f"(GROUP_CALENDAR_EVENT_ID:{group_calendar_event_id}) "
                        f"Váratlan adatbázishiba az esemény módosításakor: {exc}"
                    ),
                )

    @staticmethod
    def _normalize_kind(kind: AllowedOptions | str, ip: str) -> AllowedOptions:
        if isinstance(kind, AllowedOptions):
            return kind
        try:
            return AllowedOptions(str(kind))
        except ValueError:
            raise ValidationError(
                ip=ip,
                message="Érvénytelen 'kind' érték. Használható: SINGLE, SERIES vagy EXCEPTION.",
            )

    @staticmethod
    def _validate_basic(ip: str, calendar_id: UUID | None) -> None:
        if calendar_id is None:
            raise ValidationError(ip=ip, message="'calendar_id' kötelező.")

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
            raise ValidationError(ip=ip, message="'name' mező kötelező.")

        if start_at and end_at and start_at >= end_at:
            raise ValidationError(
                ip=ip,
                message="'start_at' korábbinak kell lennie, mint 'end_at'.",
            )

        if kind == AllowedOptions.SINGLE:
            if start_at is None or end_at is None:
                raise ValidationError(
                    ip=ip, message="SINGLE eseménynél a start_at és end_at kötelező.")
            if any(val is not None for val in (rrule, until_at, count_n, parent_id, original_start_at)):
                raise BusinessRuleError(
                    ip=ip,
                    message="SINGLE eseményhez nem adható meg rrule/until_at/count_n/parent_id/original_start_at.",
                )

        elif kind == AllowedOptions.SERIES:
            if start_at is None or end_at is None or rrule is None or not str(rrule).strip():
                raise ValidationError(
                    ip=ip,
                    message="SERIES eseménynél a start_at, end_at és rrule kötelező.",
                )
            if any(val is not None for val in (parent_id, original_start_at)):
                raise BusinessRuleError(
                    ip=ip,
                    message="SERIES esemény nem kaphat parent_id vagy original_start_at mezőt.",
                )

        elif kind == AllowedOptions.EXCEPTION:
            if parent_id is None or original_start_at is None:
                raise ValidationError(
                    ip=ip,
                    message="EXCEPTION eseménynél a parent_id és original_start_at kötelező.",
                )
            if any(val is not None for val in (rrule, until_at, count_n)):
                raise BusinessRuleError(
                    ip=ip,
                    message="EXCEPTION eseményhez rrule/until_at/count_n nem adható meg.",
                )
            if not is_cancelled and (start_at is None or end_at is None):
                raise ValidationError(
                    ip=ip,
                    message=(
                        "EXCEPTION átütemezéshez add meg a start_at és end_at értékeket. "
                        "Törléshez állítsd is_cancelled=True."
                    ),
                )

    @staticmethod
    def _load_parent(
        session: Session,
        parent_id: UUID | None,
        calendar_id: UUID,
        ip: str,
    ) -> group_calendar_event_model.GroupCalendarEvent:
        if parent_id is None:
            raise ValidationError(ip=ip, message="EXCEPTION eseményhez 'parent_id' kötelező.")

        parent: group_calendar_event_model.GroupCalendarEvent | None = (
            session.query(group_calendar_event_model.GroupCalendarEvent)
            .filter(group_calendar_event_model.GroupCalendarEvent.id == parent_id)
            .first()
        )

        if parent is None:
            raise RecordNotFoundError(
                ip=ip,
                message=f"(PARENT_ID:{parent_id}) A hivatkozott esemény nem található.",
            )

        if parent.calendar_id != calendar_id:
            raise BusinessRuleError(
                ip=ip,
                message="Kivétel csak ugyanahhoz a naptárhoz kapcsolódhat, mint a szülő esemény.",
            )

        if parent.kind == AllowedOptions.EXCEPTION.value:
            raise BusinessRuleError(
                ip=ip,
                message="EXCEPTION nem épülhet másik EXCEPTION eseményre.",
            )

        return parent
