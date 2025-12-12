from db.session import SessionLocal
from core import logger, InvalidTokenError, config
from models import push_tokens_model
import re
import datetime
from typing import Any


class PushDeactive:
    def __init__(self, ip: str, user_id: str, push_token: str) -> None:
        self.ip = ip
        self.user_id = user_id
        self.push_token = push_token
        self.valid = self.__pushtokenvalidator__()

    def __call__(self) -> Any:
        if self.valid:
            db = self.__removedb__()
            if db is True:
                return {"code": 200, "message": "Push token deaktiválva."}
            return {"code": 200, "message": "Push token már inaktív."}

    def __removedb__(self) -> bool:
        with SessionLocal() as Session:
            db_token = (
                Session.query(push_tokens_model.PushTokens)
                .filter(push_tokens_model.PushTokens.token == self.push_token)
                .first()
            )
            if db_token:
                if db_token.is_active is True:
                    db_token.is_active = False
                    db_token.update_at = datetime.datetime.now(
                        config.Timezone_OBJ
                    ).timestamp()
                    Session.commit()
                    logger.Log(
                        ip=self.ip, e=f"(PUSH_TOKEN_ID:{db_token.id}) Push token deaktiválva."
                    )
                    return True
                logger.debug(
                    ip=self.ip, e=f"(PUSH_TOKEN_ID:{db_token.id}) Push token már inaktív."
                )
                return False
            raise InvalidTokenError(
                ip=self.ip, message=f"(PUSH_TOKEN:{self.push_token}) Push token nem található."
            )

    def __pushtokenvalidator__(self) -> bool:
        if isinstance(self.push_token, str) and self.push_token:
            if re.fullmatch(r"Expo(nent)?PushToken\[[^\]]+\]", self.push_token):
                return True
            raise InvalidTokenError(
                message=f"(USER_ID:{self.user_id}) (PUSH_TOKEN:{self.push_token}) Érvénytelen push token formátum.",
                ip=self.ip,
            )
        raise InvalidTokenError(
            message=f"(USER_ID:{self.user_id}) (PUSH_TOKEN:{self.push_token}) A push token nem lehet üres.",
            ip=self.ip,
        )
