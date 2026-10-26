from fastapi import APIRouter, Depends, Request

from api.v1.poll_route import Poll_Api
from core import AuthenticationError, ValidationError
from schemas.IN.poll import CastVote, IssueVoteToken, RevokeVoteToken
from services.auth.token.access import AccessTokenUserID
from services.permissions import RequiredGroupPermissions
from services.vote import VoteServices
from utils.rate_limiter import rate_limit

app = APIRouter(
    prefix="/v1/vote",
    tags=["Vote"],
    dependencies=[Depends(rate_limit(200, 5))],
)


class Vote_Api:
    def __init__(self) -> None:
        self.VOTE = VoteServices()
        self._register_vote_routes()

    def _register_vote_routes(self) -> None:
        @RequiredGroupPermissions("group.poll.vote")
        def cast_with_bearer(user: CastVote, request: Request):
            ip = Poll_Api._get_ip(request)  # pyright: ignore[reportPrivateUsage]
            if user.Bearer is None or user.poll_id is None:
                raise ValidationError(ip=ip, message="Bearer szavazásnál a poll_id kötelező.")
            group_id = Poll_Api._to_group_uuid(ip, user.group_id or "")  # pyright: ignore[reportPrivateUsage]
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            self.VOTE.cast_vote(
                ip, Poll_Api._to_uuid(ip, user.poll_id, "poll_id"), group_id, user_id,  # pyright: ignore[reportPrivateUsage]
                [Poll_Api._to_uuid(ip, o, "option_ids") for o in user.option_ids])  # pyright: ignore[reportPrivateUsage]
            return {"voted": True}

        @app.post("/cast", dependencies=[Depends(rate_limit(30, 5))])
        def castvote(user: CastVote, request: Request):  # pyright: ignore[reportUnusedFunction]
            # Bearer esetén a megszokott csoportjogosultság-ellenőrzés fut; szavazó token csak Bearer nélkül kell.
            if user.Bearer:
                return cast_with_bearer(user=user, request=request)
            ip = Poll_Api._get_ip(request)  # pyright: ignore[reportPrivateUsage]
            if not user.token:
                raise AuthenticationError(ip=ip, message="Bearer és szavazó token is hiányzik.")
            self.VOTE.cast_vote_with_token(
                ip, user.token, [Poll_Api._to_uuid(ip, o, "option_ids") for o in user.option_ids])  # pyright: ignore[reportPrivateUsage]
            return {"voted": True}

        @app.post("/token/issue", dependencies=[Depends(rate_limit(30, 5))])
        @RequiredGroupPermissions("group.poll.modify")
        def issuevotetoken(user: IssueVoteToken, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = Poll_Api._get_ip(request)  # pyright: ignore[reportPrivateUsage]
            token, expires_at = self.VOTE.issue_token(
                ip, Poll_Api._to_uuid(ip, user.poll_id, "poll_id"),  # pyright: ignore[reportPrivateUsage]
                Poll_Api._to_group_uuid(ip, user.group_id),  # pyright: ignore[reportPrivateUsage]
                Poll_Api._to_uuid(ip, user.user_id, "user_id"), user.ttl_hours)  # pyright: ignore[reportPrivateUsage]
            return {"token": token, "expires_at": expires_at}

        @app.post("/token/revoke", dependencies=[Depends(rate_limit(30, 5))])
        @RequiredGroupPermissions("group.poll.modify")
        def revokevotetoken(user: RevokeVoteToken, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = Poll_Api._get_ip(request)  # pyright: ignore[reportPrivateUsage]
            return {"revoked": self.VOTE.revoke_tokens(
                ip, Poll_Api._to_uuid(ip, user.poll_id, "poll_id"),  # pyright: ignore[reportPrivateUsage]
                Poll_Api._to_group_uuid(ip, user.group_id),  # pyright: ignore[reportPrivateUsage]
                Poll_Api._to_uuid(ip, user.user_id, "user_id"))}  # pyright: ignore[reportPrivateUsage]


Vote_Api()
