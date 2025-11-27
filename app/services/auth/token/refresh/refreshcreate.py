import datetime
from app.db import session
from db.session import SessionLocal
import uuid6,hashlib
from models import oauth_refresh_tokens_model
from sqlalchemy.exc import IntegrityError
class RefreshTokenCreate():
    """
    TODO ÍRNI EGY COMMENT HOGY MIT CSINÁLD ÉS MIT ADD VISSZA 
    """
    def __new__(cls,user_id:str,access_token_id:str) -> str:
        expires_at = datetime.datetime.now() + datetime.timedelta(days=30)
        token = cls.__createtoken__()
        with SessionLocal() as Session:
            new_refresh = oauth_refresh_tokens_model.OAuthRefreshToken(id=token, user_id=user_id, access_token_id= access_token_id, expires_at=expires_at.timestamp())
            while True:
                try:
                    Session.add(new_refresh)
                    Session.commit()
                    break
                except IntegrityError:
                    Session.rollback()
                    new_refresh.id = cls.__createtoken__()
            # TODO LOGGER IMPORT
            return new_refresh.id
    @classmethod
    def __createtoken__(cls):
        return hashlib.sha512(str(uuid6.uuid7()).encode(encoding="utf-8")).hexdigest()