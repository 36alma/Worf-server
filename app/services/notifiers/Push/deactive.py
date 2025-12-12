from db.session import SessionLocal
from core import logger, InvalidTokenError
from models import push_tokens_model
class PushDeactive():
    def __init__(self) -> None:
        pass

    @property
    def push_token(self) -> str:
        return self.push_token
    
    @property
    def ip(self) -> str:
        return self.ip

    @property
    def user_id(self) -> str:
        return self.user_id

    def __call__(self) -> Any:
        pass

    def __removedb__(self):
        with SessionLocal() as Session:
            db_token = Session.query(push_tokens_model.PushTokens).filter(push_tokens_model.PushTokens.token == self.push_token).first()
            if db_token:
                if db_token.is_active == True:
                    pass
                else:
                    logger.debug(self.ip,)

