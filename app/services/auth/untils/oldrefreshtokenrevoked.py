from db.session import SessionLocal
from models import oauth_refresh_tokens_model
class OldRefreshTokenRevoked():
    def __new__(cls,oauth_refresh:type[oauth_refresh_tokens_model.OAuthRefreshToken]):
        with SessionLocal() as session:
            old_refresh_token = session.query(oauth_refresh).filter(oauth_refresh.id == hash,oauth_refresh.revoked == False).first()
            if old_refresh_token:
                old_refresh_token.revoked = True
                session.commit()
            else:
                # TODO IDE KÉNNE EGY OLYAN HOGY LOG IS MENNYJE VALAMI HA NEM JÓ.
                pass