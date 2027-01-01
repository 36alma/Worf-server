"""Törlő job: naponta futtatja az `audit.maintain()` mind a négy részét (szerep: worf_maint)."""
import os

from sqlalchemy import text
from sqlalchemy.engine import Engine

from audit_jobs import common


def maintain_once(db: Engine) -> None:
    # Részenként külön tranzakció: a partícióművelet zárja ne tartsa fel a többit.
    for part in ("ips", *common.CATEGORIES):
        with db.begin() as connection:
            connection.execute(text("SELECT audit.maintain(:part)"), {"part": part})
        common.log.info("maintain(%s) kész", part)


def main() -> None:
    db = common.engine()
    common.run_forever(lambda: maintain_once(db), int(os.environ.get("AUDIT_MAINT_INTERVAL", "86400")))


if __name__ == "__main__":
    main()
