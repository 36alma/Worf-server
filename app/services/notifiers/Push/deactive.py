from services.audit import writer as audit
from services.audit.actions import AuditAction
import datetime
from uuid import UUID

from core import InvalidTokenError, config, logger
from db.session import SessionLocal
from models import push_tokens_model
from services.notifiers.Push.token_format import EnsureExpoToken


class PushDeactive:
    """A felhasználó saját push tokenjének kikapcsolása (pl. kijelentkezéskor).

    Más felhasználó tokenje ugyanazt a hibát adja, mint a nem létező."""

    def __init__(self, ip: str, user_id: UUID, push_token: str) -> None:
        EnsureExpoToken(ip, user_id, push_token)
        self.ip = ip
        self.user_id = user_id
        self.push_token = push_token

    def __call__(self) -> dict[str, str | int]:
        with SessionLocal() as Session:
            db_token = Session.query(push_tokens_model.PushTokens).filter(
                push_tokens_model.PushTokens.token == self.push_token,
                push_tokens_model.PushTokens.user_id == self.user_id).first()
            if db_token is None:
                raise InvalidTokenError(ip=self.ip, extra={"user_id": str(self.user_id)}, message="Push token nem található.")
            if not db_token.is_active:
                return {"code": 200, "message": "Push token már inaktív."}
            db_token.is_active = False
            db_token.update_at = datetime.datetime.now(config.Timezone_OBJ)
            push_token_id = str(db_token.id)
            audit.record_defensive(Session, AuditAction.ACCOUNT_DEVICE_DEACTIVATED, target=self.user_id)
            Session.commit()
        logger.info(self.ip, {"push_token_id": push_token_id}, "Push token deaktiválva.")
        return {"code": 200, "message": "Push token deaktiválva."}
