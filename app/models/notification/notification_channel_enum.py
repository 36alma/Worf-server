from enum import Enum


class NotificationChannel(Enum):
    """Az értesítési csatornák. A név és az érték szándékosan azonos: az SQLAlchemy a tagok NEVÉT írja a
    Postgres enumba, így nincs eltérés a Python- és a DB-oldal között."""
    MAIL = "MAIL"
    PUSH = "PUSH"
    TELEGRAM = "TELEGRAM"
    INBOX = "INBOX"
