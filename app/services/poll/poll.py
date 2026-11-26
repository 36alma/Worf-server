from typing import Any
from uuid import UUID

from models import PollStatus
from services.poll.utils.create.create_poll import PollCreate
from services.poll.utils.create.create_poll_option import PollOptionCreate
from services.poll.utils.delete.delete_poll import PollDelete
from services.poll.utils.delete.delete_poll_option import PollOptionDelete
from services.poll.utils.get.get_poll import PollGet, PollList
from services.poll.utils.modify.modify_poll import PollActivate, PollClose, PollModify
from services.poll.utils.modify.modify_poll_option import PollOptionModify, PollOptionReorder


class PollServices:
    """Szavazások CRUD-ja és életciklusa (DRAFT -> ACTIVE -> CLOSED). Minden művelet a `group_id`-ra szűr."""

    @staticmethod
    def create_poll(ip: str, *, group_id: UUID, created_by: UUID | None, question: str,
                    options: list[str] | None = None, allow_multiple: bool = False,
                    max_choices: int | None = None, is_anonymous: bool = False,
                    show_results_before_close: bool = False) -> UUID:
        return PollCreate(
            ip, group_id=group_id, created_by=created_by, question=question, options=options,
            allow_multiple=allow_multiple, max_choices=max_choices, is_anonymous=is_anonymous,
            show_results_before_close=show_results_before_close)

    @staticmethod
    def get_poll(ip: str, poll_id: UUID, group_id: UUID, viewer_id: UUID | None = None) -> dict[str, Any]:
        return PollGet(ip, poll_id, group_id, viewer_id).model_dump(mode="json")

    @staticmethod
    def list_polls(ip: str, group_id: UUID, status: PollStatus | None = None,
                   limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
        return PollList(ip, group_id, status, limit, offset)

    @staticmethod
    def modify_poll(ip: str, poll_id: UUID, group_id: UUID, *, question: str | None = None,
                    allow_multiple: bool | None = None, max_choices: int | None = None,
                    clear_max_choices: bool = False, is_anonymous: bool | None = None,
                    show_results_before_close: bool | None = None) -> list[str]:
        return PollModify(
            ip, poll_id, group_id, question=question, allow_multiple=allow_multiple, max_choices=max_choices,
            clear_max_choices=clear_max_choices, is_anonymous=is_anonymous,
            show_results_before_close=show_results_before_close)

    @staticmethod
    def activate_poll(ip: str, poll_id: UUID, group_id: UUID, actor_user_id: UUID) -> None:
        PollActivate(ip, poll_id, group_id, actor_user_id)

    @staticmethod
    def close_poll(ip: str, poll_id: UUID, group_id: UUID, actor_user_id: UUID) -> None:
        PollClose(ip, poll_id, group_id, actor_user_id)

    @staticmethod
    def delete_poll(ip: str, poll_id: UUID, group_id: UUID) -> bool:
        return PollDelete(ip, poll_id, group_id)

    @staticmethod
    def add_option(ip: str, poll_id: UUID, group_id: UUID, text: str) -> UUID:
        return PollOptionCreate(ip, poll_id, group_id, text)

    @staticmethod
    def modify_option(ip: str, poll_id: UUID, group_id: UUID, option_id: UUID, text: str) -> bool:
        return PollOptionModify(ip, poll_id, group_id, option_id, text)

    @staticmethod
    def reorder_options(ip: str, poll_id: UUID, group_id: UUID, option_ids: list[UUID]) -> None:
        PollOptionReorder(ip, poll_id, group_id, option_ids)

    @staticmethod
    def delete_option(ip: str, poll_id: UUID, group_id: UUID, option_id: UUID) -> bool:
        return PollOptionDelete(ip, poll_id, group_id, option_id)
