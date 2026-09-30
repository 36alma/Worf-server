"""Közös sqlite-világ a dashboard-végpontok (task/panel/all, naptár, summary, activity) unit tesztjeihez."""
import datetime
import uuid

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from conftest import _prepare_env

_prepare_env()

from db.base import Base  # noqa: E402
from models import (  # noqa: E402
    MeetingMinutesStatus,
    group_calendar_event_model,
    group_calendar_model,
    group_members_models,
    group_permissions_model,
    group_role_permission_model,
    groups_model,
    meeting_minutes_history_model,
    meeting_minutes_model,
    meeting_participant_model,
    task_history_model,
    task_model,
    user_model,
)
from models.minutes.meeting_minutes_tag_model import MeetingMinutesTag  # noqa: E402

IP = "127.0.0.1"
TASK_READ = "group.task.read"
MINUTES_READ = "group.minutes.read"
MINUTES_APPROVE = "group.minutes.approve"
CALENDAR_READ = "group.calendar.read"
EVENT_READ = "group.calendar.event.read"
UTC = datetime.timezone.utc

Task = task_model.Task
TaskStatus = task_model.TaskStatus
Event = group_calendar_event_model.GroupCalendarEvent

TABLES = [
    user_model.User.__table__,
    groups_model.Groups.__table__,
    group_members_models.GroupMembers.__table__,
    group_permissions_model.GroupPermissions.__table__,
    group_role_permission_model.GroupRolePermission.__table__,
    task_model.Task.__table__,
    task_history_model.TaskHistory.__table__,
    group_calendar_model.GroupCalendar.__table__,
    group_calendar_event_model.GroupCalendarEvent.__table__,
    meeting_minutes_model.MeetingMinutes.__table__,
    MeetingMinutesTag.__table__,
    meeting_participant_model.MeetingParticipant.__table__,
    meeting_minutes_history_model.MeetingMinutesHistory.__table__,
]


def utc(*args: int) -> datetime.datetime:
    return datetime.datetime(*args, tzinfo=UTC)


class World:
    """Egy sqlite adatbázis + segédek a felhasználók, csoportok, jogok és rekordok felépítéséhez."""

    def __init__(self) -> None:
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine, tables=TABLES)
        self.factory = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)
        self._permission_ids: dict[str, uuid.UUID] = {}
        self.me = self.user("me")

    def patch(self, monkeypatch, *modules) -> None:
        for module in modules:
            monkeypatch.setattr(module, "SessionLocal", self.factory)

    def dispose(self) -> None:
        self.engine.dispose()

    def user(self, name: str, active: bool = True, full_name: str | None = None) -> uuid.UUID:
        with self.factory() as session:
            row = user_model.User(
                username=name, email=f"{name}@example.com", password="x",
                full_name=full_name or f"{name} teljes név", is_active=active)
            session.add(row)
            session.commit()
            return row.id

    def group(self, name: str = "Csoport") -> uuid.UUID:
        with self.factory() as session:
            row = groups_model.Groups(name=name)
            session.add(row)
            session.commit()
            return row.id

    def _permission_id(self, session, name: str) -> uuid.UUID:
        if name not in self._permission_ids:
            row = group_permissions_model.GroupPermissions(name=name)
            session.add(row)
            session.flush()
            self._permission_ids[name] = row.id
        return self._permission_ids[name]

    def join(self, group_id: uuid.UUID, permissions: list[str], user_id: uuid.UUID | None = None) -> None:
        """A felhasználó (alapból `me`) tagja lesz a csoportnak egy olyan szerepkörrel, amely a megadott jogokat adja."""
        role_id = uuid.uuid4()
        with self.factory() as session:
            for name in permissions:
                session.add(group_role_permission_model.GroupRolePermission(
                    group_role_id=role_id, group_permission_id=self._permission_id(session, name)))
            session.add(group_members_models.GroupMembers(
                group_id=group_id, user_id=user_id or self.me, group_role_id=role_id))
            session.commit()

    def task(
        self, group_id: uuid.UUID, summary: str = "Task", status=TaskStatus.TODO,
        assignee: uuid.UUID | None = None, reporter: uuid.UUID | None = None,
        due: datetime.datetime | None = None, archived: bool = False,
        created_at: datetime.datetime | None = None,
    ) -> uuid.UUID:
        with self.factory() as session:
            row = Task(
                issue_key=f"T-{uuid.uuid4().hex[:8].upper()}", summary=summary, group_id=group_id, status=status,
                assignee_id=assignee, reporter_id=reporter, due_at=due, is_archived=archived)
            if created_at is not None:
                row.created_at = created_at
            session.add(row)
            session.commit()
            return row.id

    def task_history(
        self, task_id: uuid.UUID, group_id: uuid.UUID, action, created_at: datetime.datetime,
        user_id: uuid.UUID | None = None, old: str | None = None, new: str | None = None,
        history_id: uuid.UUID | None = None,
    ) -> uuid.UUID:
        with self.factory() as session:
            row = task_history_model.TaskHistory(
                task_id=task_id, group_id=group_id, user_id=user_id, action_type=action,
                old_value=old, new_value=new, created_at=created_at)
            if history_id is not None:
                row.id = history_id
            session.add(row)
            session.commit()
            return row.id

    def calendar(self, group_id: uuid.UUID, name: str = "Naptár") -> uuid.UUID:
        with self.factory() as session:
            row = group_calendar_model.GroupCalendar(group_id=group_id, calendar_name=name)
            session.add(row)
            session.commit()
            return row.id

    def event(
        self, calendar_id: uuid.UUID, start: datetime.datetime | None, end: datetime.datetime | None,
        kind: str = "SINGLE", name: str = "Esemény", timezone: str = "UTC", rrule: str | None = None,
        until_at: datetime.datetime | None = None, count_n: int | None = None,
        parent_id: uuid.UUID | None = None, original_start_at: datetime.datetime | None = None,
        is_cancelled: bool = False,
    ) -> uuid.UUID:
        """A `start`/`end` időzóna nélküli falióra-idő (az esemény `timezone`-jában), mint az adatbázisban."""
        with self.factory() as session:
            row = Event(
                calendar_id=calendar_id, kind=kind, name=name, start_at=start, end_at=end, timezone=timezone,
                rrule=rrule, until_at=until_at, count_n=count_n, parent_id=parent_id,
                original_start_at=original_start_at, is_cancelled=is_cancelled)
            session.add(row)
            session.commit()
            return row.id

    def minutes(
        self, group_id: uuid.UUID, subject: str = "Jegyzőkönyv", status=MeetingMinutesStatus.APPROVED,
        deleted_at: datetime.datetime | None = None,
    ) -> uuid.UUID:
        with self.factory() as session:
            row = meeting_minutes_model.MeetingMinutes(
                group_id=group_id, subject=subject, status=status, deleted_at=deleted_at,
                meeting_date=datetime.datetime.now(UTC))
            session.add(row)
            session.commit()
            return row.id

    def pending_witness(self, minutes_id: uuid.UUID, user_id: uuid.UUID | None = None) -> None:
        with self.factory() as session:
            session.add(meeting_participant_model.MeetingParticipant(
                minutes_id=minutes_id, user_id=user_id or self.me,
                role=meeting_participant_model.MeetingParticipantRole.WITNESS,
                approval_status=meeting_participant_model.MeetingParticipantApprovalStatus.PENDING))
            session.commit()

    def minutes_history(
        self, minutes_id: uuid.UUID, group_id: uuid.UUID, action, created_at: datetime.datetime,
        user_id: uuid.UUID | None = None,
    ) -> uuid.UUID:
        with self.factory() as session:
            row = meeting_minutes_history_model.MeetingMinutesHistory(
                minutes_id=minutes_id, group_id=group_id, user_id=user_id, action_type=action, created_at=created_at)
            session.add(row)
            session.commit()
            return row.id
