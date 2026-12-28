from fastapi import APIRouter, Depends, Request

from api.v1.poll_route import Poll_Api
from core import AuthenticationError, BusinessRuleError, ValidationError, config
from schemas.IN.poll import CastVote, CastVoteBearer, IssueVoteToken, RevokeVoteToken
from services.auth.token.access import AccessTokenUserID
from services.permissions import RequiredGroupPermissions
from services.vote import VoteServices
from utils.rate_limiter import rate_limit
from utils import GetIP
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
        def cast_with_bearer(user: CastVoteBearer, request: Request):
            ip = GetIP(request)  # pyright: ignore[reportPrivateUsage]
            group_id = Poll_Api._to_group_uuid(ip, user.group_id)  # pyright: ignore[reportPrivateUsage]
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            self.VOTE.cast_vote(
                ip, Poll_Api._to_uuid(ip, user.poll_id, "poll_id"), group_id, user_id,  # pyright: ignore[reportPrivateUsage]
                [Poll_Api._to_uuid(ip, o, "option_ids") for o in user.option_ids])  # pyright: ignore[reportPrivateUsage]
            return {"voted": True}

        @app.post("/cast", dependencies=[Depends(rate_limit(30, 5))])
        def castvote(user: CastVote, request: Request):  # pyright: ignore[reportUnusedFunction]
            # Bearer esetén a megszokott csoportjogosultság-ellenőrzés fut; szavazó token csak Bearer nélkül kell,
            # és csak akkor, ha az anonim szavazás be van kapcsolva.
            ip = GetIP(request)  # pyright: ignore[reportPrivateUsage]
            if user.Bearer:
                if not user.group_id or not user.poll_id:
                    raise ValidationError(ip=ip, message="Bearer szavazásnál a group_id és a poll_id kötelező.",
                                          client_message="Bearer szavazásnál a group_id és a poll_id kötelező.", extra={})
                return cast_with_bearer(user=CastVoteBearer(
                    Bearer=user.Bearer, group_id=user.group_id, poll_id=user.poll_id, option_ids=user.option_ids,
                ), request=request)
            if not config.ANONYMOUS_VOTING:
                raise AuthenticationError(ip=ip, message="Bearer token hiányzik, az anonim szavazás ki van kapcsolva.",
                                          client_message="Bearer token kötelező.", extra={})
            if not user.token:
                raise AuthenticationError(ip=ip, message="Bearer és szavazó token is hiányzik.", extra={})
            self.VOTE.cast_vote_with_token(
                ip, user.token, [Poll_Api._to_uuid(ip, o, "option_ids") for o in user.option_ids])  # pyright: ignore[reportPrivateUsage]
            return {"voted": True}

        @app.post("/token/issue", dependencies=[Depends(rate_limit(30, 5))])
        @RequiredGroupPermissions("group.poll.modify")
        def issuevotetoken(user: IssueVoteToken, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)  # pyright: ignore[reportPrivateUsage]
            if not config.ANONYMOUS_VOTING:
                raise BusinessRuleError(ip=ip, message="Szavazó token kiadás kikapcsolt anonim szavazás mellett.",
                                        client_code=403, client_message="Az anonim szavazás ki van kapcsolva.", extra={})
            actor_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            token, expires_at = self.VOTE.issue_token(
                ip, Poll_Api._to_uuid(ip, user.poll_id, "poll_id"),  # pyright: ignore[reportPrivateUsage]
                Poll_Api._to_group_uuid(ip, user.group_id),  # pyright: ignore[reportPrivateUsage]
                Poll_Api._to_uuid(ip, user.user_id, "user_id"), actor_id, user.ttl_hours)  # pyright: ignore[reportPrivateUsage]
            return {"token": token, "expires_at": expires_at}

        @app.post("/token/revoke", dependencies=[Depends(rate_limit(30, 5))])
        @RequiredGroupPermissions("group.poll.modify")
        def revokevotetoken(user: RevokeVoteToken, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)  # pyright: ignore[reportPrivateUsage]
            return {"revoked": self.VOTE.revoke_tokens(
                ip, Poll_Api._to_uuid(ip, user.poll_id, "poll_id"),  # pyright: ignore[reportPrivateUsage]
                Poll_Api._to_group_uuid(ip, user.group_id),  # pyright: ignore[reportPrivateUsage]
                Poll_Api._to_uuid(ip, user.user_id, "user_id"))}  # pyright: ignore[reportPrivateUsage]


Vote_Api()
