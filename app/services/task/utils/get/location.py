from models import SprintStatus
from schemas.JSON.task import TaskLocation


def TaskLocationForStatus(sprint_status: SprintStatus | None) -> TaskLocation:
    """Egy task hol jelenjen meg, a hozzatartozo sprint statusza alapjan.

    Nincs kulon DB-mezo a task 'helyere' - mindig lekerdezes-idoben szarmazik
    a sprint_id + a hozzatartozo sprint.status parosbol.
    """
    if sprint_status is None or sprint_status == SprintStatus.PLANNED:
        return TaskLocation.BACKLOG
    if sprint_status == SprintStatus.ACTIVE:
        return TaskLocation.BOTH
    return TaskLocation.SPRINT
