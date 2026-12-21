from enum import Enum

from models import MeetingParticipantAttendanceMode, MeetingParticipantPresence


class Unset(Enum):
    """Jelző a módosításhoz: a mező nem érkezett, nem változik (a `None` törlést jelent)."""
    UNSET = "UNSET"


UNSET = Unset.UNSET


def PresenceFromAttended(attended: bool | None) -> MeetingParticipantPresence | None:
    """A naptár jelenléti jelölése (ott volt / nem volt) mint javasolt jelenléti mérték.
    A „részben” csak kézzel adható meg - a naptár ezt nem tárolja."""
    if attended is None:
        return None
    return MeetingParticipantPresence.FULL if attended else MeetingParticipantPresence.ABSENT


def NormalizePresenceNote(note: str | None) -> str | None:
    """Üres / csak szóközből álló megjegyzés = nincs megjegyzés."""
    if note is None:
        return None
    stripped = note.strip()
    return stripped or None


def NormalizeAttendanceMode(
    presence: MeetingParticipantPresence | None,
    attendance_mode: MeetingParticipantAttendanceMode | None,
) -> MeetingParticipantAttendanceMode | None:
    """Aki távol volt, annak nincs részvételi módja."""
    if presence == MeetingParticipantPresence.ABSENT:
        return None
    return attendance_mode
