import os
import logging
from typing import Any, cast,Callable
from loki_logger_handler.loki_logger_handler import LokiLoggerHandler
from .config import config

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

def _level_method(level: int=0) -> Callable[..., None]:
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
class Logger:
    """Az alkalmazás központi naplózó burkolója (Loki-ra küld).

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

    def _get_logger(self)-> AppLogger:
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
        extra = {**extra, "ip": ip}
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
        extra = {**extra, "ip": ip}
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
        extra = {**extra, "ip": ip}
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
            extra = {**extra, "ip": ip}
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
        if type(ip) is bool:
            ip = "-"
        extra = {**extra, "ip": ip}
        self._log.auth(msg=msg,extra=extra,stack_info=True if config.APP_DEBUG else False)
    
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
        extra = {**extra, "ip": ip}
        self._log.access(msg=msg,extra=extra,stack_info=True if config.APP_DEBUG else False)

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
        extra = {**extra, "ip": ip}
        self._log.minutes(msg=msg,extra=extra,stack_info=True if config.APP_DEBUG else False)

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
        extra = {**extra, "ip": ip}
        self._log.mail(msg,extra=extra,stack_info=True if config.APP_DEBUG else False)



logger = Logger()
