from uuid import UUID

from utils.rate_limiter import UserRateLimit

# Felhasználónkénti keretek (nem IP-nkéntiek): sok IP-ről se lehessen egy 6 jegyű kódot végigpróbálni,
# és a jelszó ismeretében se lehessen valakit emailekkel elárasztani.
_attempts = UserRateLimit("mfa_attempt", times=10, minutes=15)
_sends = UserRateLimit("mfa_send", times=5, minutes=15)


def check_mfa_attempt(ip: str, user_id: UUID) -> None:
    """2FA kód ellenőrzése ELŐTT hívandó (TOTP és email közös kerete)."""
    _attempts.check(ip, str(user_id))


def check_mfa_send(ip: str, user_id: UUID) -> None:
    """Emailes 2FA kód kiküldése ELŐTT hívandó."""
    _sends.check(ip, str(user_id))
