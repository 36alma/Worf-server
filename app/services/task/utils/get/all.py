from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from core import DatabaseError, RecordNotFoundError
from db.session import SessionLocal
from models import TaskSprintModel, task_model
from datetime import datetime
from services.task.utils.get.cover import TaskIDCorver
from services.task.utils.get.location import TaskLocationForStatus
from services.user.utils.get.user_email import GetUserEmail
from services.user.utils.get.user_fullname import GetUserFullName
from services.task.utils.get.summary import GetTaskSummary


class GetAllTaskParameter:
    # type: ignore[misc]
    def __new__(cls, ip: str, task_id: UUID) -> dict[str,
                                                     str | int | None | datetime | dict[str, str | None]]:
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_task = Session.query(
                        task_model.Task).filter(
                        task_model.Task.id == task_id).first()
                    if db_task is None:
                        raise RecordNotFoundError(
                            ip=ip, message="Task nem található.", extra={"task_id": str(task_id)})

                    subtasks = (
                        Session.query(task_model.Task.id)
                        .filter(task_model.Task.parent_task_id == db_task.id)
                        .all()
                    )
                    # TODO VALAMIKOR CSINÁLD MEG EZ IS
                    # subtasks_completed = (
                    #     Session.query(task_model.Task.id)
                    #     .filter(
                    #         task_model.Task.parent_task_id == db_task.id,
                    #         or_(
                    #             task_model.Task.status == task_model.TaskStatus.DONE,
                    #             task_model.Task.completed_at.isnot(None),
                    #         ),
                    #     ).all()
                    # )
                    data: dict[str, str | int | None | datetime | dict[str, str | None]] = {}
                    data["id"] = TaskIDCorver().encode(db_task.id)
                    data["issue_key"] = db_task.issue_key
                    data["summary"] = db_task.summary
                    data["description"] = db_task.description
                    data["task_type"] = db_task.task_type.value
                    data["status"] = db_task.status.value
                    data["priority"] = db_task.priority.value
                    data["story_points"] = db_task.story_points
                    data["due_at"] = db_task.due_at
                    data["started_at"] = db_task.started_at
                    data["completed_at"] = db_task.completed_at
                    data["is_archived"] = db_task.is_archived
                    if isinstance(db_task.parent_task_id, UUID):
                        data["parent_task_id"] = TaskIDCorver().encode(db_task.parent_task_id)
                    sprint_status = None
                    if isinstance(db_task.sprint_id, UUID):
                        data["sprint_id"] = str(db_task.sprint_id)
                        sprint_status = Session.query(TaskSprintModel.status).filter(
                            TaskSprintModel.id == db_task.sprint_id).scalar()
                    data["location"] = TaskLocationForStatus(sprint_status).value
                    if isinstance(db_task.reporter_id, UUID):
                        data["reporter"] = {
                            "reporter_email": GetUserEmail(
                                ip=ip, user_id=db_task.reporter_id), "reporter_fulname": GetUserFullName(
                                ip=ip, user_id=db_task.reporter_id)}
                    if isinstance(db_task.assignee_id, UUID):
                        data["assigneer_id"] = {
                            "assigneer_email": GetUserEmail(
                                ip=ip, user_id=db_task.assignee_id), "assigneer_fullname": GetUserFullName(
                                ip=ip, user_id=db_task.assignee_id)}
                    if len(subtasks) != 0:
                        subtasks_list: list[dict[str, str]] = []
                        for i in subtasks:
                            subtasks_temp_dict: dict[str, str] = {}
                            subtasks_temp_dict["id"] = TaskIDCorver().encode(i[0][0])
                            subtasks_temp_dict["summary"] = GetTaskSummary(ip=ip, task_id=i[0][0])
                            subtasks_list.append(subtasks_temp_dict)
                        data["subtasks_total"] = len(subtasks)

                    data["created_at"] = db_task.created_at
                    data["updated_at"] = db_task.updated_at
                    return data
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message="Váratlan adatbázishiba task lekérdezésekor.",
                    extra={"error_type": type(exc).__name__, "task_id": str(task_id), "error_message": str(exc)},
                )
