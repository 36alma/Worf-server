"""Törlő job: naponta futtatja az `audit.maintain()` mind a négy részét (szerep: worf_maint)."""
import os
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Engine

from audit_jobs import admin, common


def maintain_once(db: Engine) -> None:
    # Részenként külön tranzakció: a partícióművelet zárja ne tartsa fel a többit.
    for part in ("ips", *common.CATEGORIES):
        with db.begin() as connection:
            connection.execute(text("SELECT audit.maintain(:part)"), {"part": part})
        common.log.info("maintain(%s) kész", part)


def write_erasures(db: Engine, folder: str) -> str:
    """A törlési kérelmek másolata a DB mentésén kívül: visszaállítás után ebből kell megismételni őket (9.3)."""
    with db.begin() as connection:
        rows = connection.execute(text(
            "SELECT id::text, subject_id::text, source, requested_at FROM audit.erasures ORDER BY requested_at, id")
        ).all()
    lines = ["-- Visszaállított adatbázisra, superuserként, az app indítása ELŐTT:",
             "--   psql -X -v ON_ERROR_STOP=1 -d <db> -f erasures.sql"]
    lines += ["INSERT INTO audit.erasures (id, subject_id, source, requested_at) VALUES "  # nosec B608 - saját mezők
              f"('{UUID(row[0])}', '{UUID(row[1])}', '{row[2]}', '{row[3].isoformat()}') ON CONFLICT DO NOTHING;"
              for row in rows]
    lines += ["SELECT audit.maintain('ips');",
              "-- Ezek a fiókok a törlés után visszakerültek: töröld őket újra az appban.",
              "SELECT u.username FROM public.users u JOIN audit.erasures e ON e.subject_id = u.audit_subject_id"
              " WHERE e.source = 'account_deleted';"]
    path = os.path.join(folder, "erasures.sql")
    with open(os.open(path + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    os.replace(path + ".tmp", path)
    return path


def run_once(db: Engine, folder: str | None) -> None:
    maintain_once(db)
    if folder:
        admin.purge_old_exports(folder)
        write_erasures(db, folder)


def main() -> None:
    db = common.engine()
    folder = os.environ.get("AUDIT_EXPORT_DIR")
    common.run_forever(lambda: run_once(db, folder), int(os.environ.get("AUDIT_MAINT_INTERVAL", "86400")))


if __name__ == "__main__":
    main()
