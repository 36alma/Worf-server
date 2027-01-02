"""Megőrzési idők: zárolás és tiltás a lejárattól 30, munkamenet és eszköz az utolsó használattól 90 nap;
a régi biztonsági napló 1 év, a fájlaktivitás-napló `FILES_AUDIT_RETENTION_DAYS`."""
import datetime

from sqlalchemy import exists, or_

from core import config
from db.session import SessionLocal
from models import devices_model, oauth_access_tokens_model, oauth_refresh_tokens_model
from models.auth import email_change_reverts_model, totp_backup_codes_model
from models.files import files_audit_logs
from models.security.account_security_logs_model import account_security_logs_model
from models.security import banned_ip_model, locked_users_model

RETENTION_DAYS = 30
SESSION_RETENTION_DAYS = 90
USED_CODE_RETENTION_DAYS = 30
# mint az audit napló biztonsági eseményeinél: 1 év, 2 nap ráhagyással
OLD_SECURITY_LOG_RETENTION_DAYS = 363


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


def purge_expired_activity_logs() -> int:
    # mindkét tábla időzóna nélküli oszlopot használ
    now = datetime.datetime.now()
    Old = account_security_logs_model.AccountSecurityLogs
    Files = files_audit_logs.FileAuditLog
    with SessionLocal() as db:
        old = db.query(Old).filter(
            Old.created_at < now - datetime.timedelta(days=OLD_SECURITY_LOG_RETENTION_DAYS)
        ).delete(synchronize_session=False)
        # a metaadat sorokat a külső kulcs törli (ON DELETE CASCADE)
        files = db.query(Files).filter(
            Files.timestamp < now - datetime.timedelta(days=config.FILES_AUDIT_RETENTION_DAYS)
        ).delete(synchronize_session=False)
        db.commit()
    return old + files


def purge_expired_credentials() -> int:
    """A lejárt visszavonó linkek (a régi e-mail-címmel együtt) és a felhasznált tartalék kódok."""
    Revert = email_change_reverts_model.EmailChangeRevert
    Code = totp_backup_codes_model.TotpBackupCode
    now = datetime.datetime.now(config.Timezone_OBJ)
    with SessionLocal() as db:
        reverts = db.query(Revert).filter(Revert.expires_at < now).delete(synchronize_session=False)
        # a lecserélt kódok generáláskor azonnal törlődnek, a felhasználtak 30 nap múlva
        codes = db.query(Code).filter(Code.used_at < now - datetime.timedelta(days=USED_CODE_RETENTION_DAYS)).delete(
            synchronize_session=False)
        db.commit()
    return reverts + codes
