"""Szavazás értesítések (aktiválás, lezárás, szavazó token kiadása).

A hívók a tranzakció sikeres commitja után, a session lezárása után hívják ezeket. Az értesítés hibái csak
naplózódnak: egy sikertelen kiküldés nem szakíthatja meg a már commitolt műveletet."""
import asyncio
import datetime
from uuid import UUID

from sqlalchemy.orm import Session as OrmSession

from conf.notifiers.structures.poll.poll_activated import PollActivated
from conf.notifiers.structures.poll.poll_closed import PollClosed
from conf.notifiers.structures.poll.vote_token_issued import VoteTokenIssued
from core import logger
from models.group.group_members_models import GroupMembers
from services.group.utils.get.group_name import GetGroupName
from services.notifiers.Main.notifiers import Notifiers

CHANNELS = ["mail", "push", "telegram"]


def group_member_ids(session: OrmSession, group_id: UUID) -> list[UUID]:
    """A csoport összes tagja; a címzett-szűrést (aktív, jogosult, kiváltó kihagyása) a kiküldő végzi."""
    rows = session.query(GroupMembers.user_id).filter(GroupMembers.group_id == group_id).all()
    return [row[0] for row in rows]


def notify_poll_activated(
    ip: str, *, poll_id: UUID, group_id: UUID, actor_user_id: UUID, member_ids: list[UUID],
    question: str, allow_multiple: bool, max_choices: int | None, is_anonymous: bool,
) -> None:
    if not member_ids:
        return
    try:
        group_name = GetGroupName(ip=ip, group_id=group_id)
        if not isinstance(group_name, str):
            return
        notifier = PollActivated(
            receiver_user_id=member_ids, question=question, group_name=group_name,
            allow_multiple=allow_multiple, max_choices=max_choices, is_anonymous=is_anonymous,
        ).with_context(group_id=group_id, entity_type="poll", entity_id=poll_id, actor_user_id=actor_user_id,
                       dedupe_key=f"poll.activated:{poll_id}")
        asyncio.run(Notifiers(ip=ip, types=CHANNELS, message_obj=notifier)())
    except Exception as e:
        logger.error(ip, {"error_type": type(e).__name__, "poll_id": str(poll_id), "error_message": str(e)}, "Szavazás indítási értesítés küldése sikertelen.")


def notify_poll_closed(
    ip: str, *, poll_id: UUID, group_id: UUID, actor_user_id: UUID, member_ids: list[UUID], question: str,
) -> None:
    if not member_ids:
        return
    try:
        group_name = GetGroupName(ip=ip, group_id=group_id)
        if not isinstance(group_name, str):
            return
        notifier = PollClosed(
            receiver_user_id=member_ids, question=question, group_name=group_name,
        ).with_context(group_id=group_id, entity_type="poll", entity_id=poll_id, actor_user_id=actor_user_id,
                       dedupe_key=f"poll.closed:{poll_id}")
        asyncio.run(Notifiers(ip=ip, types=CHANNELS, message_obj=notifier)())
    except Exception as e:
        logger.error(ip, {"error_type": type(e).__name__, "poll_id": str(poll_id), "error_message": str(e)}, "Szavazás lezárási értesítés küldése sikertelen.")


def notify_vote_token_issued(
    ip: str, *, poll_id: UUID, group_id: UUID, actor_user_id: UUID, user_id: UUID, question: str,
    expires_at: datetime.datetime,
) -> None:
    """A nyers token szándékosan nincs a paraméterek között: az értesítésbe sosem kerülhet."""
    try:
        group_name = GetGroupName(ip=ip, group_id=group_id)
        if not isinstance(group_name, str):
            return
        notifier = VoteTokenIssued(
            receiver_user_id=[user_id], question=question, group_name=group_name, expires_at=expires_at,
        ).with_context(group_id=group_id, entity_type="poll", entity_id=poll_id, actor_user_id=actor_user_id,
                       dedupe_key=f"poll.vote_token:{poll_id}")
        asyncio.run(Notifiers(ip=ip, types=CHANNELS, message_obj=notifier)())
    except Exception as e:
        logger.error(ip, {"error_type": type(e).__name__, "poll_id": str(poll_id), "error_message": str(e)}, "Szavazó token értesítés küldése sikertelen.")
