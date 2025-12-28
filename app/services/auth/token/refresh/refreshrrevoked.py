import datetime
from db.session import SessionLocal
from models import oauth_refresh_tokens_model
from core import config,InvalidTokenError,logger
class RefreshTokenRevoked():
    """
    Refresh token visszavonására szolgáló helper objektum.
    Paraméterek:
        ip: A kérés IP címe.
        refresh_token: A refresh token.

    Visszatérési érték:
        A refresh token visszavonásának eredménye.

    Kivételek:
        InvalidTokenError: Ha a refresh token érvénytelen.
        InvalidTokenError: Ha a refresh token lejárt.
        InvalidTokenError: Ha a refresh token visszavonásra került.

    Példa:
        refresh_token_revoked = RefreshTokenRevoked(ip="127.0.0.1",refresh_token="1234567890")()
        if refresh_token_revoked == True:
            return {"message": "A refresh token visszavonva."}
    """
    def __init__(self,ip:str,refresh_token:str) -> None:
        self.ip = ip
        self.refresh_token = refresh_token
    def __call__(self) -> bool|None:
        with SessionLocal() as Session: 
            rft = Session.query(oauth_refresh_tokens_model.OAuthRefreshToken).filter(oauth_refresh_tokens_model.OAuthRefreshToken.id == refresh_token).first()
            now = datetime.datetime.now(config.Timezone_OBJ).timestamp()
            if rft:
                if rft.expires_at > now:
                    rft.revoked = True
                    Session.commit()
                    logger.auth(ip=ip,types="RefreshTokenRevoked",e=f"(USER_ID:{rft.user_id}) Refresh token visszavonva.")
                    return True
                elif rft.expires_at < now:
                    raise InvalidTokenError(ip=ip,message=f"(USER_ID:{rft.user_id}) Lejárt token: a hitelesítési folyamat nem érvényes.")
            else:
                raise InvalidTokenError(ip=ip,message=f"(TOKEN:{refresh_token}) A művelet nem hajtható végre: ismeretlen token.")

