from db.session import SessionLocal
from core import config
from models import oauth_refresh_tokens_model, oauth_access_tokens_model
import datetime
from services.auth.auth_utils.shacreate import SHACreate


class NewRefreshTokenCreate():
    """New refresh token létrehozására szolgáló helper objektum.

    Példa:
        new_refresh_token = NewRefreshTokenCreate(jti:dict[str,str],oauth_access:type[oauth_access_tokens_model.OAuthAccessToken],access_token_hash:str)
        print(new_refresh_token)

    Paraméterek:
        jti: A JTI.
    """
    def __new__(cls, jti: dict[str, str], oauth_access: type[oauth_access_tokens_model.OAuthAccessToken], access_token_hash: str) -> str:  # type: ignore[misc]
        with SessionLocal() as session:
            new_refresh_token_token = SHACreate()
            new_refresh_token_expires_at: datetime.datetime = datetime.datetime.now(
                config.Timezone_OBJ) + datetime.timedelta(days=30)
            new_refresh_token = oauth_refresh_tokens_model.OAuthRefreshToken(
                id=new_refresh_token_token,
                access_token_id=session.query(
                    oauth_access.id).filter(
                    oauth_access.token == access_token_hash,
                    ~oauth_access.revoked == False,
                    oauth_access.expires_at > datetime.datetime.now(
                        config.Timezone_OBJ)).first(),
                expires_at=new_refresh_token_expires_at
            )
            session.add(new_refresh_token)
            session.commit()
        return new_refresh_token_token
