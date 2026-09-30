import datetime

from core import config


def AsAware(value: datetime.datetime) -> datetime.datetime:
    """Egyes DB-driverek (pl. MariaDB) a `DateTime(timezone=True)` oszlopból is naiv értéket adnak vissza;
    azt a konfigurált időzónában értelmezzük, hogy összehasonlítható legyen az aware `now`-val."""
    if value.tzinfo is None:
        localized: datetime.datetime = config.Timezone_OBJ.localize(value)
        return localized
    return value


def TrashExpiresAt(deleted_at: datetime.datetime, retention_days: int) -> datetime.datetime:
    """Eddig állítható vissza a `deleted_at`-kor kukába tett jegyzőkönyv."""
    return AsAware(deleted_at) + datetime.timedelta(days=retention_days)
