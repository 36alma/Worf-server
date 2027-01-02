import hashlib
import hmac
import json
import os
import logging
import re
from uuid import UUID
from typing import Any, cast,Callable
from loki_logger_handler.loki_logger_handler import LokiLoggerHandler


def _env_bool(key: str, default: bool = False) -> bool:
    """Környezeti változó logikai értéke (``1/true/yes``), hibás vagy hiányzó érték esetén ``default``."""
    value = os.getenv(key)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes"}


def _env_int(key: str, default: int) -> int:
    """Környezeti változó egész értéke, hibás vagy hiányzó érték esetén ``default``."""
    try:
        return int(os.getenv(key, default))
    except (TypeError, ValueError):
        return default


class _LoggerSettings:
    """A logger beállításai közvetlenül a környezetből.

    A ``core.config`` nem importálható innen: a ``config`` az import során a
    core kivételeket használja, azok pedig ezt a loggert (körkörös import).
    Az értékek és alapértékek megegyeznek a ``core.config``-éval.
    """

    @property
    def APP_NAME(self) -> str:
        return os.getenv("APP_NAME", "Worf")

    @property
    def APP_DEBUG(self) -> bool:
        return _env_bool("APP_DEBUG")

    @property
    def LOKI_URL(self) -> str:
        # A handler pontosan a megadott URL-re POST-ol, ezért a push útvonal is kell.
        url = os.getenv("LOKI_URL", "http://localhost:3100").rstrip("/")
        return url if url.endswith("/loki/api/v1/push") else f"{url}/loki/api/v1/push"

    @property
    def LOKI_AUTH_ENABLED(self) -> bool:
        return _env_bool("LOKI_AUTH_ENABLED")

    @property
    def LOKI_USERNAME(self) -> str | None:
        return os.getenv("LOKI_USERNAME", "") if self.LOKI_AUTH_ENABLED else None

    @property
    def LOKI_PASSWORD(self) -> str | None:
        return os.getenv("LOKI_PASSWORD", "") if self.LOKI_AUTH_ENABLED else None

    @property
    def LOKI_COMPRESSED(self) -> bool:
        return _env_bool("LOKI_COMPRESSED")

    @property
    def LOKI_SELF_ERROR_ENABLED(self) -> bool:
        return _env_bool("LOKI_SELF_ERROR_ENABLED")

    @property
    def ACCESS_LOG_LEVEL(self) -> int:
        return _env_int("ACCESS_LOG_LEVEL", 24)

    @property
    def MAIL_LOG_LEVEL(self) -> int:
        return _env_int("MAIL_LOG_LEVEL", 23)

    @property
    def MINUTES_LOG_LEVEL(self) -> int:
        return _env_int("MINUTES_LOG_LEVEL", 25)

    @property
    def AUTH_LOG_LEVEL(self) -> int:
        return _env_int("AUTH_LOG_LEVEL", 26)


config = _LoggerSettings()

_ip_cipher: Any = None


def _encrypt_ip(ip: str) -> str:
    """Az IP-címet a meglévő ``DataEncryption``-nel titkosítja (lusta importtal).

    Args:
        ip (str): A nyers IP-cím.

    Returns:
        str: A titkosított érték.
    """
    global _ip_cipher
    if _ip_cipher is None:
        from .security.data_encryption import DataEncryption
        _ip_cipher = DataEncryption()
    return str(_ip_cipher.encrypt(ip))


def _safe_ip(ip: str | bool) -> str:
    """A logba kerülő IP: ``bool`` és ``"-"`` marad ``"-"``, minden más titkosítva.

    A titkosítás hibája sosem kivétel: ``"[REDACTED]"`` kerül a logba.
    """
    if type(ip) is bool or ip == "-":
        return "-"
    try:
        return _encrypt_ip(str(ip))
    except Exception:
        return "[REDACTED]"

def pii(value: object) -> str:
    """Személyes adat (e-mail, név) titkosítva a logba, az IP-címmel azonos módon."""
    return _safe_ip(str(value))


_UUID_RE = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.IGNORECASE)
_ALIAS_RE = re.compile(r"u_[0-9a-f]{16}")
_alias_key: bytes | None = None


def _alias_digest(value: str) -> str:
    """Az érték kulcsos (HMAC-SHA256) lenyomata ``u_<16 hex>`` alakban.

    A kulcs a ``DATA_ENCRYPTION_KEY``-ből származik, saját címkével elválasztva.
    """
    global _alias_key
    if _alias_key is None:
        from core import config as app_config
        _alias_key = hmac.digest(app_config.DATA_ENCRYPTION_KEY.encode("utf-8"), b"worf-log-user-alias", "sha256")
    return "u_" + hmac.new(_alias_key, value.encode("utf-8"), hashlib.sha256).hexdigest()[:16]


def user_alias(value: object) -> str:
    """Felhasználó-azonosító állandó álneve a logba.

    Ugyanaz a felhasználó mindig ugyanazt az álnevet kapja, így a napló kereshető
    marad, de a nyers azonosító nem kerül ki. Szövegben minden UUID-t lecserél.
    Oda-vissza keresés: ``scripts/log_user_alias.py``.

    Args:
        value (object): UUID, vagy UUID-(ka)t tartalmazó szöveg.

    Returns:
        str: Az álnév; hiba esetén ``"[REDACTED]"``, sosem a nyers érték.
    """
    text = str(value)
    if text in {"", "-", "None"} or _ALIAS_RE.fullmatch(text):
        return text
    try:
        aliased, count = _UUID_RE.subn(lambda match: _alias_digest(str(UUID(match.group()))), text)
        return aliased if count else _alias_digest(text)
    except Exception:
        return "[REDACTED]"


# Bekapcsolt audit naplónál az auth napló nem lehet második audit: csak az esemény kódja és a
# ``request_id`` marad, IP, felhasználó-azonosító és álnév nem (az audit eseményben megvan).
_AUTH_CODE_KEYS = frozenset({"event", "types", "error_type", "feature"})
_EMAIL_RE = re.compile(r"[^\s@'\"<>]+@[^\s@'\"<>]+\.[^\s@'\"<>]+")


def _audit_active() -> bool:
    try:
        from core import config as app_config
        return bool(app_config.AUDIT_ENABLED)
    except Exception:
        return False


def _auth_code_only(extra: dict[str, Any], msg: str) -> tuple[dict[str, Any], str]:
    """Az auth bejegyzés szűkítése a kódokra; az üzenetből az azonosítók is kikerülnek."""
    from services.audit import context as audit_context
    kept = {key: value for key, value in extra.items() if key in _AUTH_CODE_KEYS}
    current = audit_context.current()
    if current is not None:
        kept["request_id"] = str(current.request_id)
    for pattern in (_UUID_RE, _ALIAS_RE, _EMAIL_RE):
        msg = pattern.sub("[…]", msg)
    return kept, msg


# A ``logging`` ezeket a kulcsokat nem engedi felülírni az ``extra``-ból.
_RESERVED_RECORD_KEYS = frozenset(logging.makeLogRecord({}).__dict__) | {"message", "asctime"}


# Ezek a mezők személyes adatot tartalmazhatnak, ezért mindig titkosítva kerülnek a logba.
# A kivételek szövege is ilyen: az SQLAlchemy a paramétereket, a Postgres DETAIL sora
# pedig az ütköző értéket (pl. e-mail címet) írja bele.
_ENCRYPTED_EXTRA_KEYS = frozenset({
    "error_message", "error_detail", "exc_orig",
    "updates", "raw_value", "telegram_id", "user_telegram_id",
    "post_title", "group_calendar_event_name",
    "calendar_name", "calendar_description", "group_name", "group_description",
})


# Felhasználót azonosító mezők: a logba állandó álnévként kerülnek (lásd ``user_alias``).
_USER_ID_EXTRA_KEYS = frozenset({
    "user_id", "user_ids", "actor_user_id", "existing_user_id",
    "invited_user_id", "invited_by_user_id", "marked_by_user_id",
    "author_id", "commenter_id", "requested_by", "reviewer_id",
})


def _alias_field(value: Any) -> Any:
    """Egy felhasználó-azonosító mező álnevesítése; listánál elemenként, ``None`` marad."""
    if value is None:
        return None
    if isinstance(value, list):
        return [_alias_field(item) for item in cast(list[object], value)]
    return user_alias(value)


def _prepare_extra(extra: dict[str, Any], ip: str | bool) -> dict[str, Any]:
    """Az ``extra`` mezők JSON-kompatibilissé alakítása és a titkosított IP hozzáadása.

    Az ``_ENCRYPTED_EXTRA_KEYS`` mezői titkosítva kerülnek ki; visszafejtés:
    ``DataEncryption().decrypt(érték)``. A ``_USER_ID_EXTRA_KEYS`` mezői álnevet kapnak.

    A Loki formázó ``default`` nélkül hívja a ``json.dumps``-ot, ezért egy nyers
    UUID vagy datetime miatt az egész naplósor elveszne. A ``LogRecord`` saját
    mezőivel ütköző kulcsok (pl. ``name``, ``filename``) ``extra_`` előtagot kapnak,
    mert a ``logging`` ezekre ``KeyError``-t dob, ami elfedné az eredeti hibát.
    """
    raw: dict[str, Any] = json.loads(json.dumps(extra, default=str))
    raw.update({key: pii(raw[key]) for key in _ENCRYPTED_EXTRA_KEYS & raw.keys() if raw[key] is not None})
    raw.update({key: _alias_field(raw[key]) for key in _USER_ID_EXTRA_KEYS & raw.keys()})
    safe = {f"extra_{key}" if key in _RESERVED_RECORD_KEYS else key: value for key, value in raw.items()}
    safe["ip"] = _safe_ip(ip)
    return safe


def redact(value: str, keep: int = 0) -> str:
    """Érzékeny szöveg biztonságos kitakarása naplózáshoz.

    SECURITY: alapértelmezetten SEMMILYEN karaktert nem szivárogtatunk ki a
    tokenből/titokból a logokba (korábban az első 8 karaktert megmutatta).

    Args:
        value (str): A kitakarandó token, jelszó vagy egyéb titok.
        keep (int): Az elejéből megtartott karakterek száma. ``0`` vagy
            kisebb érték esetén teljes kitakarás történik.

    Returns:
        str: ``"[empty]"`` üres bemenetre, ``"[REDACTED]"`` ha ``keep <= 0``,
        egyébként az első ``keep`` karakter és a ``"…[REDACTED]"`` jelzés.
    """
    if not value:
        return "[empty]"
    if keep <= 0:
        return "[REDACTED]"
    return value[:keep] + "…[REDACTED]"  # SECURITY FIX: VULN-005

def _level_method(level: int = 0) -> Callable[..., None]:
    """Egyedi naplózási szinthez tartozó logger metódust állít elő.

    Args:
        level (int): Az egyedi naplózási szint numerikus értéke.

    Returns:
        Callable[..., None]: A ``logging.Logger`` példányhoz köthető metódus,
        amely csak akkor naplóz, ha az adott szint engedélyezett.
    """
    def method(self: logging.Logger, message: str, *args: Any, **kwargs: Any) -> None:
        """Üzenetet naplóz az egyedi szinten, ha az engedélyezett.

        Args:
            self (logging.Logger): A naplózó példány.
            message (str): A naplózandó üzenet.
            *args (Any): Az üzenet formázási argumentumai.
            **kwargs (Any): További ``logging`` kulcsszavas paraméterek
                (pl. ``extra``).

        Returns:
            None
        """
        if self.isEnabledFor(level):
            self._log(level, message, args, **kwargs)
    return method

class AppLogger(logging.Logger):
    """``logging.Logger`` kiterjesztése az alkalmazás egyedi szintjeivel.

    Attributes:
        minutes (Callable[..., None]): Jegyzőkönyv-audit szintű naplózás.
        auth (Callable[..., None]): Hitelesítési események naplózása.
        access (Callable[..., None]): Hozzáférési események naplózása.
        mail (Callable[..., None]): E-mail küldési események naplózása.
    """
    minutes = _level_method(config.MINUTES_LOG_LEVEL)
    auth = _level_method(config.AUTH_LOG_LEVEL)
    access = _level_method(config.ACCESS_LOG_LEVEL)
    mail = _level_method(config.MAIL_LOG_LEVEL)


class _ConsoleFormatter(logging.Formatter):
    """Konzolos formázó: szint, üzenet és a hiba típusa. Az ``extra`` többi mezője csak a Lokiba kerül."""

    def format(self, record: logging.LogRecord) -> str:
        error_type = getattr(record, "error_type", None)
        return f"{record.levelname}: {record.getMessage()}" + (f" ({error_type})" if error_type else "")


class Logger:
    """Az alkalmazás központi naplózó burkolója (Loki-ra küld).

    Indulás közben a figyelmeztetések és hibák a konzolra (stderr) is kikerülnek, hogy Loki nélkül
    is látszódjon, miért nem indul el a szerver; lásd ``startup_finished``.

    Minden metódus ugyanazt a szignatúrát követi: az IP-cím, a strukturált
    ``extra`` mezők és az üzenet. A ``debug`` csak ``APP_DEBUG=true`` esetén ír.
    Ha ``config.APP_DEBUG`` igaz, minden bejegyzés a hívási vermet is
    tartalmazza (``stack_info=True``).

    Attributes:
        _log (AppLogger): A mögöttes ``AppLogger`` példány.
        _extraloglevel (dict[int, str]): Egyedi szintek számérték → név párosai.
    """

    def __init__(self) -> None:
        """Létrehozza a loggert, regisztrálja az egyedi szinteket és a Loki handlert.

        Returns:
            None
        """
        self._injectlogleveldict()
        self._addextraloglevel()
        logging.setLoggerClass(AppLogger)
        self._log = self._get_logger()
        self._log.setLevel(logging.DEBUG)
        self._log.propagate = False
        if not self._log.handlers:
            self._log.addHandler(LokiLoggerHandler(
                url=config.LOKI_URL,
                labels={"app": config.APP_NAME},
                auth=(config.LOKI_USERNAME, config.LOKI_PASSWORD) if config.LOKI_AUTH_ENABLED else None,
                timeout=10,
                compressed=config.LOKI_COMPRESSED,
                enable_self_errors=config.LOKI_SELF_ERROR_ENABLED,
            ))
        self._console = logging.StreamHandler()
        self._console.setLevel(logging.WARNING)
        self._console.setFormatter(_ConsoleFormatter())
        self._log.addHandler(self._console)

    def startup_finished(self) -> None:
        """Az indulás végén leállítja a konzolos kiírást; onnantól minden csak a Lokiba megy.

        Returns:
            None
        """
        self._log.removeHandler(self._console)


    def _addextraloglevel(self) -> None:
        """Regisztrálja az egyedi naplózási szintneveket a ``logging`` modulban.

        Returns:
            None
        """
        for k,v in self._extraloglevel.items():
            logging.addLevelName(k,v)


    def _injectlogleveldict(self) -> None:
        """Felépíti az egyedi szintek (MINUTES, AUTH, ACCESS, MAIL) szótárát.

        Returns:
            None
        """
        self._extraloglevel:dict[int,str] = {
            config.MINUTES_LOG_LEVEL: "MINUTES",
            config.AUTH_LOG_LEVEL:"AUTH",
            config.ACCESS_LOG_LEVEL:"ACCESS",
            config.MAIL_LOG_LEVEL:"MAIL"
            }

    def _get_logger(self) -> AppLogger:
        """Lekéri az alkalmazás nevén regisztrált loggert.

        Returns:
            AppLogger: A ``config.APP_NAME`` nevű logger ``AppLogger`` típusra szűkítve.
        """
        return cast(AppLogger,logging.getLogger(config.APP_NAME))


    def error(self, ip: str | bool,extra: dict[str, Any],msg:str) -> None:
        """Hibaszintű (ERROR) bejegyzést ír.

        Args:
            ip (str | bool): A kliens IP-címe. Ha ``bool`` (pl. ismeretlen
                forrás), a napló ``"-"`` értéket kap.
            extra (dict[str, Any]): Strukturált kiegészítő mezők; az ``ip``
                kulcs automatikusan hozzáadódik.
            msg (str): A naplózandó üzenet. Ha ``config.APP_DEBUG`` igaz, a
                bejegyzés a hívási vermet is tartalmazza.

        Returns:
            None
        """
        if type(ip) is bool:
            ip = "-"
        extra = _prepare_extra(extra, ip)
        self._log.error(msg=msg, extra=extra,stack_info=True if config.APP_DEBUG else False)

    def warning(self, ip: str | bool, extra:dict[str,Any],msg:str) -> None:
        """Figyelmeztetés (WARNING) szintű bejegyzést ír.

        Args:
            ip (str | bool): A kliens IP-címe. Ha ``bool`` (pl. ismeretlen
                forrás), a napló ``"-"`` értéket kap.
            extra (dict[str, Any]): Strukturált kiegészítő mezők; az ``ip``
                kulcs automatikusan hozzáadódik.
            msg (str): A naplózandó üzenet. Ha ``config.APP_DEBUG`` igaz, a
                bejegyzés a hívási vermet is tartalmazza.

        Returns:
            None
        """
        if type(ip) is bool:
            ip = "-"
        extra = _prepare_extra(extra, ip)
        self._log.warning(msg=msg,extra=extra,stack_info=True if config.APP_DEBUG else False)


    def info(self, ip: str | bool, extra:dict[str,Any],msg:str) -> None:
        """Tájékoztató (INFO) bejegyzést ír.

        Args:
            ip (str | bool): A kliens IP-címe. Ha ``bool`` (pl. ismeretlen
                forrás), a napló ``"-"`` értéket kap.
            extra (dict[str, Any]): Strukturált kiegészítő mezők; az ``ip``
                kulcs automatikusan hozzáadódik.
            msg (str): A naplózandó üzenet. Ha ``config.APP_DEBUG`` igaz, a
                bejegyzés a hívási vermet is tartalmazza.

        Returns:
            None
        """
        if type(ip) is bool:
            ip = "-"
        extra = _prepare_extra(extra, ip)
        self._log.info(msg=msg,extra=extra,stack_info=True if config.APP_DEBUG else False)

    def debug(self, ip: str | bool, extra:dict[str,Any], msg:str) -> None:
        """Hibakeresési (DEBUG) bejegyzést ír, csak ha az ``APP_DEBUG`` környezeti változó ``true``.

        Args:
            ip (str | bool): A kliens IP-címe. Ha ``bool`` (pl. ismeretlen
                forrás), a napló ``"-"`` értéket kap.
            extra (dict[str, Any]): Strukturált kiegészítő mezők; az ``ip``
                kulcs automatikusan hozzáadódik.
            msg (str): A naplózandó üzenet. Ha ``config.APP_DEBUG`` igaz, a
                bejegyzés a hívási vermet is tartalmazza.

        Returns:
            None
        """
        if os.getenv("APP_DEBUG", "False").lower() == "true":
            if type(ip) is bool:
                ip = "-"
            extra = _prepare_extra(extra, ip)
            self._log.debug(msg=msg,extra=extra,stack_info=True if config.APP_DEBUG else False)

    def auth(self, ip: str | bool, extra:dict[str,Any],msg:str) -> None:
        """Hitelesítési (AUTH) bejegyzést ír.

        Args:
            ip (str | bool): A kliens IP-címe. Ha ``bool`` (pl. ismeretlen
                forrás), a napló ``"-"`` értéket kap.
            extra (dict[str, Any]): Strukturált kiegészítő mezők; az ``ip``
                kulcs automatikusan hozzáadódik.
            msg (str): A naplózandó üzenet. Ha ``config.APP_DEBUG`` igaz, a
                bejegyzés a hívási vermet is tartalmazza.

        Returns:
            None
        """
        if _audit_active():
            ip = "-"
            extra, msg = _auth_code_only(extra, msg)
        if type(ip) is bool:
            ip = "-"
        extra = _prepare_extra(extra, ip)
        self._log.auth(message=msg,extra=extra,stack_info=True if config.APP_DEBUG else False)

    def access(self, ip: str | bool, extra:dict[str,Any],msg:str) -> None:
        """Hozzáférési (ACCESS) bejegyzést ír.

        Args:
            ip (str | bool): A kliens IP-címe. Ha ``bool`` (pl. ismeretlen
                forrás), a napló ``"-"`` értéket kap.
            extra (dict[str, Any]): Strukturált kiegészítő mezők; az ``ip``
                kulcs automatikusan hozzáadódik.
            msg (str): A naplózandó üzenet. Ha ``config.APP_DEBUG`` igaz, a
                bejegyzés a hívási vermet is tartalmazza.

        Returns:
            None
        """
        if type(ip) is bool:
            ip = "-"
        extra = _prepare_extra(extra, ip)
        self._log.access(message=msg,extra=extra,stack_info=True if config.APP_DEBUG else False)

    def minutes(self, ip: str | bool, extra:dict[str,Any],msg:str) -> None:
        """Jegyzőkönyv-audit (MINUTES) bejegyzést ír.

        Args:
            ip (str | bool): A kliens IP-címe. Ha ``bool`` (pl. ismeretlen
                forrás), a napló ``"-"`` értéket kap.
            extra (dict[str, Any]): Strukturált kiegészítő mezők; az ``ip``
                kulcs automatikusan hozzáadódik.
            msg (str): A naplózandó üzenet. Ha ``config.APP_DEBUG`` igaz, a
                bejegyzés a hívási vermet is tartalmazza.

        Returns:
            None
        """
        if type(ip) is bool:
            ip = "-"
        extra = _prepare_extra(extra, ip)
        self._log.minutes(message=msg,extra=extra,stack_info=True if config.APP_DEBUG else False)

    def mail(self, ip: str | bool, extra:dict[str,Any],msg:str) -> None:
        """E-mail (MAIL) bejegyzést ír.

        Args:
            ip (str | bool): A kliens IP-címe. Ha ``bool`` (pl. ismeretlen
                forrás), a napló ``"-"`` értéket kap.
            extra (dict[str, Any]): Strukturált kiegészítő mezők; az ``ip``
                kulcs automatikusan hozzáadódik.
            msg (str): A naplózandó üzenet. Ha ``config.APP_DEBUG`` igaz, a
                bejegyzés a hívási vermet is tartalmazza.

        Returns:
            None
        """
        if type(ip) is bool:
            ip = "-"
        extra = _prepare_extra(extra, ip)
        self._log.mail(msg,extra=extra,stack_info=True if config.APP_DEBUG else False)


    def flush(self) -> bool:
        """Azonnal elküldi a várakozó naplósorokat a Lokinak.

        A kezelő egyébként háttérszálon küld, és a hibát elnyeli; ahol a művelet
        csak naplózva mehet végbe, ott ezzel ellenőrizhető a küldés.

        Returns:
            bool: ``True``, ha a küldés hibátlan volt.
        """
        success = True
        for handler in self._log.handlers:
            if isinstance(handler, LokiLoggerHandler):
                handler.error = False
                handler._send()  # pyright: ignore[reportPrivateUsage]
                success = success and not handler.error
        return success


logger = Logger()
