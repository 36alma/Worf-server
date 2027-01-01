"""Megőrzési idők: zárolás és tiltás a lejárattól 30, munkamenet és eszköz az utolsó használattól 90 nap."""
import datetime

from sqlalchemy import exists, or_

from core import config
from db.session import SessionLocal
from models import devices_model, oauth_access_tokens_model, oauth_refresh_tokens_model
from models.security import banned_ip_model, locked_users_model

RETENTION_DAYS = 30
SESSION_RETENTION_DAYS = 90


def _before(days: int) -> datetime.datetime:
    return datetime.datetime.now(config.Timezone_OBJ) - datetime.timedelta(days=days)


def purge_expired_protection_records() -> int:
    limit = _before(RETENTION_DAYS)
    Locked, Banned = locked_users_model.LockedUsers, banned_ip_model.BannedIP
    with SessionLocal() as db:
        locks = db.query(Locked).filter(or_(Locked.lifted_at < limit, Locked.expires_at < limit)).delete(
            synchronize_session=False)
        bans = db.query(Banned).filter(or_(Banned.unban_at < limit, Banned.expires_at < limit)).delete(
            synchronize_session=False)
        db.commit()
    return locks + bans


def purge_expired_sessions() -> int:
    limit = _before(SESSION_RETENTION_DAYS)
    Access = oauth_access_tokens_model.OAuthAccessToken
    Refresh = oauth_refresh_tokens_model.OAuthRefreshToken
    Devices = devices_model.Devices
    with SessionLocal() as db:
        refresh = db.query(Refresh).filter(Refresh.expires_at < limit).delete(synchronize_session=False)
        # az access token törlése a refresh tokenjét is vinné: a még élő párhoz tartozó marad
        access = db.query(Access).filter(
            Access.expires_at < limit, ~exists().where(Refresh.access_token_id == Access.id)
        ).delete(synchronize_session=False)
        devices = db.query(Devices).filter(Devices.last_authentication < limit).delete(synchronize_session=False)
        db.commit()
    return refresh + access + devices
