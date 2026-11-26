import datetime
from uuid import UUID

from services.vote.utils.cast_vote import VoteCast
from services.vote.utils.vote_token import VoteCastWithToken, VoteTokenIssue, VoteTokenRevoke


class VoteServices:
    @staticmethod
    def cast_vote(ip: str, poll_id: UUID, group_id: UUID, user_id: UUID, option_ids: list[UUID]) -> None:
        VoteCast(ip, poll_id, group_id, user_id, option_ids)

    @staticmethod
    def issue_token(ip: str, poll_id: UUID, group_id: UUID, user_id: UUID, actor_user_id: UUID,
                    ttl_hours: int = 72) -> tuple[str, datetime.datetime]:
        return VoteTokenIssue(ip, poll_id, group_id, user_id, actor_user_id, ttl_hours)

    @staticmethod
    def revoke_tokens(ip: str, poll_id: UUID, group_id: UUID, user_id: UUID) -> int:
        return VoteTokenRevoke(ip, poll_id, group_id, user_id)

    @staticmethod
    def cast_vote_with_token(ip: str, raw_token: str, option_ids: list[UUID]) -> None:
        VoteCastWithToken(ip, raw_token, option_ids)
