import os
from datetime import datetime
from typing import Any


def redact(value: str, keep: int = 0) -> str:
    """Return a safely redacted version of a sensitive string.

    SECURITY: alapértelmezetten SEMMILYEN karaktert nem szivárogtatunk ki a
    tokenből/titokból a logokba (korábban az első 8 karaktert megmutatta).
    """
    if not value:
        return "[empty]"
    if keep <= 0:
        return "[REDACTED]"
    return value[:keep] + "…[REDACTED]"  # SECURITY FIX: VULN-005


def _ensure_log_dir() -> None:
    log_dir = "/var/log/worf"
    if not os.path.exists(log_dir):
        try:
            os.makedirs(log_dir, mode=0o755, exist_ok=True)
        except (OSError, PermissionError):
            pass


class Logger:
    """
    Logger osztaly, amely a worf alkalmazas kulonbozo naploit irja a
    /var/log/worf mappaba.

    Hasznalat pelda:
        logger = Logger()
        logger.error("127.0.0.1", "Hiba tortent")
        logger.debug("127.0.0.1", {"payload": "adat"})

    Visszateresi ertek:
        Minden nyilvanos metodus None-ot ad vissza; a hivas a fajlba irassal
        ter visszaertek nelkul.

    Felmerulo kivetel(ek):
        PermissionError: ha a folyamatnak nincs joga letrehozni/irni a fajlt.
        FileNotFoundError: ha a /var/log/worf konyvtar nem letezik.
        OSError: mas altalanos fajlrendszer-hibak eseten.
    """

    def error(self, ip: str | bool, e: Any) -> None:
        _ensure_log_dir()
        log: str = "/var/log/worf/error.log"
        if type(ip) is bool:
            ip = "-"
        try:
            if not os.path.exists(log):
                with open(file=log, mode="w", encoding="utf-8") as f:
                    f.write(f"[{datetime.now()}] [{ip}] {e}\n")
            else:
                with open(file=log, mode="a", encoding="utf-8") as f:
                    f.write(f"[{datetime.now()}] [{ip}] {e}\n")
        except (OSError, PermissionError):
            pass

    def warning(self, ip: str | bool, e: Any) -> None:
        _ensure_log_dir()
        log: str = "/var/log/worf/warning.log"
        if type(ip) is bool:
            ip = "-"
        try:
            if not os.path.exists(log):
                with open(file=log, mode="w", encoding="utf-8") as f:
                    f.write(f"[{datetime.now()}] [{ip}] {e}\n")
            else:
                with open(file=log, mode="a", encoding="utf-8") as f:
                    f.write(f"[{datetime.now()}] [{ip}] {e}\n")
        except (OSError, PermissionError):
            pass

    def info(self, ip: str | bool, e: Any) -> None:
        _ensure_log_dir()
        log: str = "/var/log/worf/info.log"
        if type(ip) is bool:
            ip = "-"
        try:
            if not os.path.exists(log):
                with open(file=log, mode="w", encoding="utf-8") as f:
                    f.write(f"[{datetime.now()}] [{ip}] {e}\n")
            else:
                with open(file=log, mode="a", encoding="utf-8") as f:
                    f.write(f"[{datetime.now()}] [{ip}] {e}\n")
        except (OSError, PermissionError):
            pass

    def debug(self, ip: str | bool, e: Any) -> None:
        if os.getenv("APP_DEBUG", "False").lower() == "true":
            _ensure_log_dir()
            log: str = "/var/log/worf/debug.log"
            if type(ip) is bool:
                ip = "-"
            try:
                if not os.path.exists(log):
                    with open(file=log, mode="w", encoding="utf-8") as f:
                        f.write(f"[{datetime.now()}] [{ip}] {e}\n")
                else:
                    with open(file=log, mode="a", encoding="utf-8") as f:
                        f.write(f"[{datetime.now()}] [{ip}] {e}\n")
            except (OSError, PermissionError):
                pass

    def auth(self, ip: str | bool, types: str, e: Any) -> None:
        _ensure_log_dir()
        log: str = "/var/log/worf/auth.log"
        if type(ip) is bool:
            ip = "-"
        try:
            if not os.path.exists(log):
                with open(file=log, mode="w", encoding="utf-8") as f:
                    f.write(f"[{datetime.now()}] [{ip}] [{types}] {e}\n")
            else:
                with open(file=log, mode="a", encoding="utf-8") as f:
                    f.write(f"[{datetime.now()}] [{ip}] [{types}] {e}\n")
        except (OSError, PermissionError):
            pass

    def access(self, ip: str | bool, e: Any) -> None:
        _ensure_log_dir()
        log: str = "/var/log/worf/access.log"
        if type(ip) is bool:
            ip = "-"
        try:
            if not os.path.exists(log):
                with open(file=log, mode="w", encoding="utf-8") as f:
                    f.write(f"[{datetime.now()}] [{ip}] {e}\n")
            else:
                with open(file=log, mode="a", encoding="utf-8") as f:
                    f.write(f"[{datetime.now()}] [{ip}] {e}\n")
        except (OSError, PermissionError):
            pass

    def minutes(self, ip: str | bool, types: str, e: Any) -> None:
        """Jegyzőkönyv audit napló (archiválás, törlés, visszaállítás, végleges törlés).

        `types`: ARCHIVE | UNARCHIVE | DELETE | RESTORE | PURGE.
        """
        _ensure_log_dir()
        log: str = "/var/log/worf/minutes.log"
        if type(ip) is bool:
            ip = "-"
        try:
            if not os.path.exists(log):
                with open(file=log, mode="w", encoding="utf-8") as f:
                    f.write(f"[{datetime.now()}] [{ip}] [{types}] {e}\n")
            else:
                with open(file=log, mode="a", encoding="utf-8") as f:
                    f.write(f"[{datetime.now()}] [{ip}] [{types}] {e}\n")
        except (OSError, PermissionError):
            pass

    def mail(self, ip: str | bool, e: Any) -> None:
        log: str = "/var/log/worf/mail.log"
        if type(ip) is bool:
            ip = "-"
        if not os.path.exists(log):
            with open(file=log, mode="w", encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] [{ip}] {e}\n")
        elif os.path.exists(log):
            with open(file=log, mode="a", encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] [{ip}] {e}\n")

    def Log(self, ip: str | bool, e: Any) -> None:
        log: str = "/var/log/worf/log.log"
        if type(ip) is bool:
            ip = "-"
        if not os.path.exists(log):
            with open(file=log, mode="w", encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] [{ip}] {e}\n")
        elif os.path.exists(log):
            with open(file=log, mode="a", encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] [{ip}] {e}\n")


logger = Logger()
