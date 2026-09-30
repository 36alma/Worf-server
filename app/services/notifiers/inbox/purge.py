import datetime
from typing import Any, cast

from sqlalchemy import CursorResult, delete, or_

from db.session import SessionLocal
from models import NotificationInboxItem

Item = NotificationInboxItem


def PurgeExpiredInboxItems(retention_days: int, trash_days: int) -> int:
    """Véglegesen törli a `trash_days`-nél régebben törölt és a `retention_days`-nél régebbi inbox-elemeket.
    A CleanupScheduler hívja; visszatér a törölt sorok számával."""
    now = datetime.datetime.now(datetime.timezone.utc)
    with SessionLocal() as Session:
        with Session.begin():
            result = cast(CursorResult[Any], Session.execute(delete(Item).where(or_(
                Item.deleted_at < now - datetime.timedelta(days=trash_days),
                Item.created_at < now - datetime.timedelta(days=retention_days),
            )).execution_options(synchronize_session=False)))
            return result.rowcount
