"""Admin fiókmódosítás utáni várakozási idő."""
import datetime

from core import config

ADMIN_CHANGE_COOLDOWN = datetime.timedelta(hours=72)


def in_admin_cooldown(changed_at: object) -> bool:
    """Igaz, ha a megadott admin módosítás óta még nem telt el a várakozási idő."""
    if not isinstance(changed_at, datetime.datetime):
        return False
    if changed_at.tzinfo is None:
        changed_at = changed_at.replace(tzinfo=config.Timezone_OBJ)
    return datetime.datetime.now(config.Timezone_OBJ) - changed_at < ADMIN_CHANGE_COOLDOWN
