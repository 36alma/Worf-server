"""A folyamatok közös részei: DB-kapcsolat, riasztás, ismételt futtatás."""
import datetime
import logging
import os
import smtplib
import ssl
import time
from collections.abc import Callable
from email.message import EmailMessage

from sqlalchemy import URL, create_engine
from sqlalchemy.engine import Engine

log = logging.getLogger("audit")

CATEGORIES = ("security", "admin", "access_denied")
# Az `audit.maintain()` ennyi ideig tartja meg egy hónap partícióját a hónap elejétől.
KEEP = {"security": 365 - 2, "admin": 365 - 2, "access_denied": 90 - 2}


def required(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise SystemExit(f"Hiányzó környezeti változó: {name}")
    return value


def engine(user_var: str = "DB_USER", password_var: str = "DB_PASS") -> Engine:
    url = URL.create(
        "postgresql+psycopg2", username=required(user_var), password=required(password_var),
        host=required("DB_HOST"), port=int(os.environ.get("DB_PORT", "5432")), database=required("DB_NAME"))
    return create_engine(url, hide_parameters=True, pool_pre_ping=True)


def month_start(moment: datetime.datetime) -> datetime.date:
    return moment.astimezone(datetime.timezone.utc).date().replace(day=1)


def next_month(month: datetime.date) -> datetime.date:
    return (month + datetime.timedelta(days=32)).replace(day=1)


def partition_name(category: str, month: datetime.date) -> str:
    return f"events_{category}_{month:%Y%m}"


def alert(problems: list[str]) -> None:
    """Naplóba ír, és ha `AUDIT_ALERT_EMAIL` meg van adva, levelet is küld. Csak technikai adat megy ki."""
    for problem in problems:
        log.error("AUDIT_ALERT %s", problem)
    recipient = os.environ.get("AUDIT_ALERT_EMAIL")
    if not problems or not recipient:
        return
    message = EmailMessage()
    message["Subject"] = "WORF audit riasztás"
    message["From"] = os.environ.get("MAIL_FROM_ADDRESS", recipient)
    message["To"] = recipient
    message.set_content("\n".join(problems))
    try:
        with smtplib.SMTP(required("MAIL_HOST"), int(os.environ.get("MAIL_PORT", "587")), timeout=30) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            if os.environ.get("MAIL_USERNAME"):
                smtp.login(os.environ["MAIL_USERNAME"], required("MAIL_PASSWORD"))
            smtp.send_message(message)
    except (OSError, smtplib.SMTPException) as exc:
        log.error("AUDIT_ALERT a riasztó levél nem küldhető el: %s", type(exc).__name__)


def run_forever(job: Callable[[], None], interval: int) -> None:
    """`interval` 0 esetén egyszer fut (a hibát továbbadja), egyébként ismétel és a hibáról riaszt."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if interval <= 0:
        job()
        return
    while True:
        try:
            job()
        except Exception as exc:  # noqa: BLE001 - a folyamat nem állhat le egy átmeneti hibán
            alert([f"a futás hibával leállt: {type(exc).__name__}"])
        time.sleep(interval)
