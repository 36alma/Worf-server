from enum import Enum


class TaskLocation(str, Enum):
    """Egy task hol jelenjen meg a frontend nezeteiben, a sprintje statusza alapjan szarmaztatva."""

    BACKLOG = "BACKLOG"
    SPRINT = "SPRINT"
    BOTH = "BOTH"
