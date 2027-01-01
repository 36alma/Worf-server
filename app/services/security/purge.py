"""A zárolások és tiltások törlése: a lejárattól vagy feloldástól számított 30 nap után."""
import datetime

from sqlalchemy import or_

from core import config
from db.session import SessionLocal
from models.security import banned_ip_model, locked_users_model

RETENTION_DAYS = 30


def purge_expired_protection_records() -> int:
    limit = datetime.datetime.now(config.Timezone_OBJ) - datetime.timedelta(days=RETENTION_DAYS)
    Locked, Banned = locked_users_model.LockedUsers, banned_ip_model.BannedIP
    with SessionLocal() as db:
        locks = db.query(Locked).filter(or_(Locked.lifted_at < limit, Locked.expires_at < limit)).delete(
            synchronize_session=False)
        bans = db.query(Banned).filter(or_(Banned.unban_at < limit, Banned.expires_at < limit)).delete(
            synchronize_session=False)
        db.commit()
    return locks + bans
