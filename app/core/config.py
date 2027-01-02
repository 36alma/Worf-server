import os
import uuid
from .errorhandel import UnsafeOperationError, DatabaseError, ConfigError
import pytz
import re


def _parse_client_ids(value: str | None) -> frozenset[str]:
    """Vesszővel elválasztott OAuth client_id-k: UUID (regisztrált kliens) vagy https URL (CIMD kliens)."""
    ids: set[str] = set()
    for item in (part.strip() for part in (value or "").split(",")):
        if not item:
            continue
        if not item.startswith("https://"):
            try:
                item = str(uuid.UUID(item))
            except ValueError as exc:
                raise ConfigError(
                    "Az OAUTH_FIRST_PARTY_CLIENT_IDS elemei UUID-k vagy https URL-ek lehetnek.", extra={}) from exc
        ids.add(item)
    return frozenset(ids)


def _parse_bool(value: str | bool | None, default: bool = False) -> bool:
    """Környezeti változó szövegét logikai értékké alakítja.

    Args:
        value (str | bool | None): A nyers érték (``"1"/"true"/"yes"`` vagy
            ``"0"/"false"/"no"``, kis- és nagybetűtől függetlenül).
        default (bool): Az érték, ha ``value`` ``None``. Alapértelmezés: ``False``.

    Returns:
        bool: Az értelmezett logikai érték.

    Raises:
        ValueError: Ha a szöveg nem felismerhető logikai érték.
    """
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    if value.strip().lower() in {"1", "true", "yes"}:
        return True
    if value.strip().lower() in {"0", "false", "no"}:
        return False
    raise ValueError(f"Invalid boolean config value: {value!r}")


class Config:
    """Az alkalmazás központi, önellenőrző konfigurációja.

    Az összes környezeti változót importáláskor egyszer olvassa be, majd
    ``_validate_all`` segítségével érvényesíti. Alapértelmezett/helyőrző titkok
    esetén az indulás megtagadva (``UnsafeOperationError``/``ConfigError``).

    Attributes:
        ENV (str): Futtatási környezet (``dev``, ``pre``, ``prod``).
        APP_NAME (str): Az alkalmazás neve.
        DB_TYPE (str): Adatbázis típusa (``postgresql``, ``mariadb``, ``mysql``).
        AUTH_JWT_SECRET (str): A JWT aláíró titok.
        AUTH_JWT_ALGORITHM (str): A JWT algoritmus (``HS256``/``HS384``/``HS512``).
        DATA_ENCRYPTION_KEY (str): Mezőszintű titkosítás jelszava.
        DATA_ENCRYPTION_SALT (bytes): Mezőszintű titkosítás sója.
        STORAGE_PROVIDER (str): Fájltároló szolgáltató (``minio``, ``s3``, ``r2``).
        OAUTH_ISSUER (str): OAuth 2.1 kibocsátó azonosító (alapból ``API_URL``).
        Timezone_OBJ (pytz.BaseTzInfo): Az alkalmazás időzónája.
    """
    def __init__(self) -> None:
        """Beolvassa a környezeti változókat, betölti az alrendszerek konfigurációját és érvényesít.

        Returns:
            None

        Raises:
            UnsafeOperationError: Hibás konfigurációs érték vagy nem biztonságos
                (alapértelmezett) beállítás esetén.
            ConfigError: Hiányzó kötelező beállításnál.
        """
        try:
            self.APP_SUPPORT_DATABASE_TYPE: list[str] = ["postgresql", "mariadb", "mysql"]
            self.APP_SUPPORT_JWT_ALGORITHM: list[str] = ["HS256", "HS384", "HS512"]
            self.ENV: str = os.getenv("ENV", default="dev")
            self.OPEN_REGISTER = _parse_bool(os.getenv("OPEN_REGISTER"), default=False)
            # Szavazó tokenes (Bearer nélküli) szavazás. Kikapcsolva csak Bearer tokennel lehet szavazni.
            self.ANONYMOUS_VOTING: bool = _parse_bool(os.getenv("ANONYMOUS_VOTING"), default=False)
            self.LOAD_DEFAULT_CONFIG = _parse_bool(
                os.getenv("LOAD_DEFAULT_CONFIG"),
                default=True)
            self.APP_NAME: str = os.getenv("APP_NAME", default="Worf")
            self.API_URL: str = os.getenv("API_URL", default="http://localhost:6060")
            self.APP_PORT: int = int(os.getenv(key="APP_PORT", default=6060))
            self.APP_DEBUG: bool = _parse_bool(
                os.getenv(key="APP_DEBUG"),
                default=False)
            self.WORF_AUTH: bool = _parse_bool(
                os.getenv(key="WORF_AUTH"),
                default=True)
            self.LOKI_URL: str = os.getenv("LOKI_URL", default="http://localhost:3100")
            self.LOKI_AUTH_ENABLED: bool = _parse_bool(
                os.getenv(key="LOKI_AUTH_ENABLED"),
                default=False)
            self.LOKI_USERNAME: str | None = os.getenv("LOKI_USERNAME", default="") if self.LOKI_AUTH_ENABLED else None
            self.LOKI_PASSWORD: str | None = os.getenv("LOKI_PASSWORD", default="") if self.LOKI_AUTH_ENABLED else None
            self.LOKI_TIMEOUT: int = int(os.getenv("LOKI_TIMEOUT", default=10))
            self.LOKI_COMPRESSED: bool = _parse_bool(
                os.getenv(key="LOKI_COMPRESSED"),
                default=True)
            self.LOKI_SELF_ERROR_ENABLED: bool = _parse_bool(
                os.getenv(key="LOKI_SELF_ERROR_ENABLED"),
                default=False)
            self.ACCESS_LOG_LEVEL:int = int(os.getenv("ACCESS_LOG_LEVEL",default=24))
            self._load_database_config()
            self._load_audit_config()

            self.MAIL_ENABLED: bool = _parse_bool(
                os.getenv(key="MAIL_ENABLED"),
                default=False)
            self.SUPPORT_MAIL: str | None = os.getenv(key="SUPPORT_MAIL", default=None)
            self.Timezone = os.getenv("TimeZone", default="Europe/Budapest")
            self.Timezone_OBJ = pytz.timezone(self.Timezone)
            self.TELEGRAM: bool = _parse_bool(
                os.getenv(key="TELEGRAM"),
                default=False)
            self.DOMAIN: str = os.getenv(key="Domain", default="localhost")
            self.SSL: bool = _parse_bool(
                os.getenv(key="SSL"),
                default=False)
            self.AUTH_JWT_SECRET: str = os.getenv("AUTH_JWT_SECRET", "YOURJWTSECRETKEY")
            self.AUTH_JWT_ALGORITHM: str = os.getenv("AUTH_JWT_ALGORITHM", "HS256").upper()
            self.EXPO_ECHANCED_SECURITY_MODE: bool = _parse_bool(
                os.getenv("EXPO_ECHANCED_SECURITY_MODE"), default=True)
            self.EXPO_PUSH_URL: str = os.getenv(
                "EXPO_PUSH_URL", default="https://exp.host/--/api/v2/push/send")
            self.DATA_ENCRYPTION_KEY: str = os.getenv(
                "DATA_ENCRYPTION_KEY", default="YOURDATAENCRYPTIONKEY")
            self.DATA_ENCRYPTION_SALT: bytes = bytes.fromhex(
                os.getenv("DATA_ENCRYPTION_SALT", default="00"))
            self.REDIS_HOST: str = os.getenv("REDIS_HOST", default="127.0.0.1")
            self.REDIS_PORT: str = os.getenv("REDIS_PORT", default="6379")
            self.GROUP_KEY: bytes = bytes.fromhex((os.getenv("GROUP_KEY") or ""))
            self.USER_KEY: bytes = bytes.fromhex((os.getenv("USER_KEY") or ""))
            self.ROLE_KEY: bytes = bytes.fromhex((os.getenv("ROLE_KEY") or ""))
            self.TOTP_KEY: bytes = bytes.fromhex((os.getenv("TOTP_KEY") or ""))
            self.TASK_KEY: bytes = bytes.fromhex((os.getenv("TASK_KEY") or ""))
            self.FILESIDKEY: bytes = bytes.fromhex((os.getenv("FILESIDKEY") or ""))
            self.FOLDERIDKEY: bytes = bytes.fromhex((os.getenv("FOLDERIDKEY") or ""))
            self.TASK_HISTORY_KEY: bytes = bytes.fromhex((os.getenv("TASK_HISTORY_KEY") or ""))
            self.POST_CATEGORY_KEY: bytes = bytes.fromhex((os.getenv("POST_CATEGORY_KEY") or ""))
            self.POST_KEY: bytes = bytes.fromhex((os.getenv("POST_KEY") or ""))
            self.MEETING_MINUTES_KEY: bytes = bytes.fromhex((os.getenv("MEETING_MINUTES_KEY") or ""))
            self._load_notification_config()
            self._load_storage_config()
            self._load_sentry_config()

            if self.SSL is True:
                self.SSL_COUNTRY_NAME: str = os.getenv(key="SSL_COUNTRY_NAME", default="HU")
                self.SSL_ORGANIZATION_NAME: str = os.getenv(
                    key="SSL_ORGANIZATION_NAME", default="Worf App")
                self.SSL_COMMON_NAME: str = os.getenv(key="SSL_COMMON_NAME", default="localhost")
                self.SSL_IPv4_ADDRESS: str = os.getenv(
                    key="SSL_ipaddress_ipv4", default="127.0.0.1")
                self.SSL_IPv6_ADDRESS: str = os.getenv(key="SSL_ipaddress_ipv6", default="::1")
                self.SSL_AUTO_MODE: bool = _parse_bool(
                    os.getenv(key="SSL_AUTO_MODE"),
                    default=True)

            self._load_mail_config()
            self._load_telegram_config()
            self._load_minutes_ai_import_config()
            self._load_minutes_integration_config()

            if self.EXPO_ECHANCED_SECURITY_MODE:
                self.EXPO_ACCESS_TOKEN = os.getenv("EXPO_ACCESS_TOKEN", default=None)

            self._load_oauth_config()

            self._validate_all()

        except ValueError as ve:
            raise UnsafeOperationError(
                "Hibás konfigurációs érték.", extra={"error_type": type(ve).__name__, "error_message": str(ve)})

    def _load_database_config(self) -> None:
        """Betölti az adatbázis kapcsolati beállításokat (típus, host, port, felhasználó, jelszó, név).

        Returns:
            None
        """
        self.DB_TYPE: str = os.getenv("DB_TYPE", "PostgresSQL").lower()
        self.DB_HOST = os.getenv(key="DB_HOST", default="db")
        self.DB_PORT: int = int(os.getenv(key="DB_PORT", default=3306))
        self.DB_USER = os.getenv(key="DB_USER", default="worf-user")
        self.DB_PASS = os.getenv(key="DB_PASS", default="secretpass")
        self.DB_NAME = os.getenv(key="DB_NAME", default="worf")

    def _load_storage_config(self) -> None:
        """Betölti a fájltárolók (MinIO, S3, R2) beállításait és a takarítási időt.

        Returns:
            None
        """
        self.STORAGE_PROVIDER: str = os.getenv("STORAGE_PROVIDER", "minio").lower()
        self.MINIO_ACCESS_KEY: str = os.getenv(
            "MINIO_ACCESS_KEY", os.getenv("MINIO_ROOT_USER", ""))
        self.MINIO_SECRET_KEY: str = os.getenv(
            "MINIO_SECRET_KEY", os.getenv("MINIO_ROOT_PASSWORD", ""))
        self.MINIO_ROOT_USER: str = self.MINIO_ACCESS_KEY
        self.MINIO_ROOT_PASSWORD: str = self.MINIO_SECRET_KEY
        self.MINIO_ENDPOINT: str = os.getenv("MINIO_ENDPOINT", "http://127.0.0.1:9000").strip()
        self.MINIO_PUBLIC_ENDPOINT: str = os.getenv("MINIO_PUBLIC_ENDPOINT", "").strip() or self.MINIO_ENDPOINT
        self.MINIO_BUCKET: str = os.getenv("MINIO_BUCKET", "worf_files")
        self.CLEANUP_DAYS: int = int(os.getenv("CLEANUP_DAYS", "30"))
        self.S3_ACCESS_KEY: str = os.getenv("S3_ACCESS_KEY", "")
        self.S3_SECRET_KEY: str = os.getenv("S3_SECRET_KEY", "")
        self.S3_ENDPOINT: str = os.getenv("S3_ENDPOINT", "https://s3.amazonaws.com").strip()
        self.S3_BUCKET: str = os.getenv("S3_BUCKET", "worf-files")
        self.R2_ACCESS_KEY: str = os.getenv("R2_ACCESS_KEY", "")
        self.R2_SECRET_KEY: str = os.getenv("R2_SECRET_KEY", "")
        self.R2_ENDPOINT: str = os.getenv("R2_ENDPOINT",
                                          "https://ACCOUNTID.r2.cloudflarestorage.com").strip()
        self.R2_BUCKET: str = os.getenv("R2_BUCKET", "worf-files")

    def _load_sentry_config(self) -> None:
        """Betölti és ellenőrzi a Sentry beállításokat.

        Returns:
            None

        Raises:
            ConfigError: Ha a Sentry engedélyezett DSN nélkül, vagy a mintavételi
                arány / PII flag érvénytelen.
        """
        self.SENTRY_ENABLED: bool = _parse_bool(
            os.getenv("SENTRY_ENABLED"),
            default=False)
        self.SENTRY_DSN: str = os.getenv("SENTRY_DSN", "")
        self.SENTRY_TRACES_SAMPLE_RATE: float = float(
            os.getenv("SENTRY_TRACES_SAMPLE_RATE", default=1.0))
        self.SENTRY_SEND_DEFAULT_PII: bool = _parse_bool(
            os.getenv("SENTRY_SEND_DEFAULT_PII"),
            default=False)
        if self.SENTRY_ENABLED is True and self.SENTRY_DSN == "":
            raise ConfigError(
                "A SENTRY_DSN környezeti változó kötelező, ha a SENTRY engedélyezve van.", extra={})
        if self.SENTRY_TRACES_SAMPLE_RATE not in [0.0, 1.0]:
            raise ConfigError(
                f"A SENTRY_TRACES_SAMPLE_RATE környezeti változó érvénytelen értéken van. Kérlek, módosítsd a biztonság érdekében. ({self.SENTRY_TRACES_SAMPLE_RATE})", extra={})
        if self.SENTRY_SEND_DEFAULT_PII not in [True, False]:
            raise ConfigError(
                f"A SENTRY_SEND_DEFAULT_PII környezeti változó érvénytelen értéken van. Kérlek, módosítsd a biztonság érdekében. ({self.SENTRY_SEND_DEFAULT_PII})", extra={})

    def _load_mail_config(self) -> None:
        """Betölti az SMTP levelezés beállításait, ha a ``MAIL_ENABLED`` igaz.

        Returns:
            None

        Raises:
            UnsafeOperationError: Hiányzó felhasználó/feladó, nem támogatott driver,
                kikapcsolt titkosítás vagy hiányzó host/port esetén.
            ConfigError: Hiányzó ``MAIL_PASSWORD`` esetén.
        """
        if self.MAIL_ENABLED is True:
            self.MAIL_DEBUG: bool = _parse_bool(
                os.getenv(key="MAIL_DEBUG"),
                default=False)
            self.MAIL_DRIVER: str = os.getenv(key="MAIL_DRIVER", default="smtp")
            self.MAIL_HOST: str = os.getenv(key="MAIL_HOST", default="smtp.gmail.com")
            self.MAIL_PORT: int = int(os.getenv(key="MAIL_PORT", default=587))
            self.MAIL_USERNAME: str = str(os.getenv(key="MAIL_USERNAME"))
            self.MAIL_PASSWORD: str = str(os.getenv(key="MAIL_PASSWORD"))
            self.MAIL_ENCRYPTION: bool = _parse_bool(
                os.getenv(key="MAIL_ENCRYPTION"),
                default=True)
            self.MAIL_START_TLS: bool = _parse_bool(os.getenv("MAIL_START_TLS"), False)
            self.MAIL_USE_TLS: bool = _parse_bool(os.getenv("MAIL_USE_TLS"), True)
            self.MAIL_FROM_ADDRESS: str = str(os.getenv(key="MAIL_FROM_ADDRESS"))
            self.MAIL_FROM_NAME: str = os.getenv(key="MAIL_FROM_NAME", default="Worf App")
            self.MAIL_LOG_LEVEL:int = int(os.getenv("MAIL_LOG_LEVEL",default=23))
            if self.MAIL_USERNAME == "" or self.MAIL_FROM_ADDRESS == "":
                raise UnsafeOperationError(
                    "A MAIL_USERNAME és MAIL_FROM_ADDRESS környezeti változók kötelezőek, ha a MAIL engedélyezve van.", extra={})
            if self.MAIL_DRIVER not in ["smtp"]:
                raise UnsafeOperationError(
                    "Érvénytelen MAIL_DRIVER érték. Jelenleg csak az 'smtp' támogatott.", extra={})
            if not self.MAIL_ENCRYPTION:
                raise UnsafeOperationError(
                    "Érvénytelen MAIL_ENCRYPTION ki van kapcsolva érdemes használni.", extra={})
            if self.MAIL_HOST == "" or self.MAIL_PORT == 0:
                raise UnsafeOperationError(
                    "A MAIL_HOST és MAIL_PORT környezeti változók kötelezőek, ha a MAIL engedélyezve van.", extra={})
            if self.MAIL_PASSWORD == "":
                raise ConfigError(
                    "A MAIL_PASSWORD környezeti változó kötelező, ha a MAIL engedélyezve van.", extra={})

    def _load_telegram_config(self) -> None:
        """Betölti a Telegram bot kulcsot és a webhook titkot.

        Returns:
            None

        Raises:
            ConfigError: Ha a ``TELEGRAM`` engedélyezett, de a bot kulcs vagy a
                webhook titok hiányzik.
        """
        self.TELEGRAM_BOT_KEY: str = str(os.getenv(key="TELEGRAM_BOT_KEY", default=""))
        self.TELEGRAM_WEBHOOK_SECRET: str = str(
            os.getenv(key="TELEGRAM_WEBHOOK_SECRET", default=""))
        if self.TELEGRAM:
            if self.TELEGRAM_BOT_KEY == "":
                raise ConfigError(
                    "A TELEGRAM_BOT_KEY környezeti változó kötelező, ha a TELEGRAM engedélyezve van.", extra={})
            if self.TELEGRAM_WEBHOOK_SECRET == "":
                raise ConfigError(
                    "A TELEGRAM_WEBHOOK_SECRET környezeti változó kötelező, ha a TELEGRAM engedélyezve van.", extra={})

    def _load_minutes_integration_config(self) -> None:
        # 4. fázis: automatikus csoportos Post létrehozása jegyzőkönyv
        # jóváhagyásakor. Nincs idempotens seed-mechanizmus a Post
        # kategóriákhoz (a jogosultságokkal ellentétben) - az üzemeltető egy
        # egyszeri `create_post_category` hívás után ide állítja be a kapott
        # azonosítót. Ha üres, az auto-post funkció egyszerűen kimarad.
        """Betölti a jegyzőkönyv-integráció, kuka-megőrzés és naplószint beállításait.

        Returns:
            None
        """
        raw_category_id = os.getenv("MEETING_MINUTES_POST_CATEGORY_ID", default="")
        self.MEETING_MINUTES_POST_CATEGORY_ID: uuid.UUID | None = (
            uuid.UUID(raw_category_id) if raw_category_id else None)
        # Törölt (kukába tett) jegyzőkönyv eddig állítható vissza; utána a
        # CleanupScheduler véglegesen törli.
        self.MINUTES_TRASH_RETENTION_DAYS: int = int(os.getenv("MINUTES_TRASH_RETENTION_DAYS", "30"))
        # Kukába tett bejegyzés eddig állítható vissza; utána a CleanupScheduler véglegesen törli.
        self.POST_TRASH_RETENTION_DAYS: int = int(os.getenv("POST_TRASH_RETENTION_DAYS", "30"))
        # A fájlaktivitás-napló (ki mit töltött fel, le, törölt) megőrzése napban.
        self.FILES_AUDIT_RETENTION_DAYS: int = int(os.getenv("FILES_AUDIT_RETENTION_DAYS") or "365")
        # Logba a szintjént adod meg hogy milyen prioritasu logokat szeretnel kuldeni.
        self.MINUTES_LOG_LEVEL: int = int(os.getenv("MINUTES_LOG_LEVEL", default=25))

    def _load_minutes_ai_import_config(self) -> None:
        # Jegyzőkönyv-import (3. fázis): meglévő Word/PDF jegyzőkönyvek AI-alapú
        # (Anthropic API) mezőkinyerése. Alapból KIKAPCSOLVA - csak a config-flag
        # bekapcsolása esetén kötelező az API-kulcs.
        """Betölti a jegyzőkönyv AI-importálás (Anthropic API) beállításait.

        Returns:
            None
        """
        self.MINUTES_AI_IMPORT_ENABLED: bool = _parse_bool(
            os.getenv("MINUTES_AI_IMPORT_ENABLED"), default=False)
        self.ANTHROPIC_API_KEY: str = os.getenv("ANTHROPIC_API_KEY", default="")
        self.ANTHROPIC_MODEL: str = os.getenv("ANTHROPIC_MODEL", default="claude-opus-5")
        self.ANTHROPIC_MAX_TOKENS: int = int(os.getenv("ANTHROPIC_MAX_TOKENS", default=8192))
        self.ANTHROPIC_TIMEOUT_SECONDS: int = int(
            os.getenv("ANTHROPIC_TIMEOUT_SECONDS", default=60))

    def _validate_minutes_ai_config(self) -> None:
        """Ellenőrzi, hogy AI-import engedélyezésekor megadták-e az API kulcsot.

        Returns:
            None

        Raises:
            ConfigError: Ha az ``ANTHROPIC_API_KEY`` üres, de az import engedélyezett.
        """
        if self.MINUTES_AI_IMPORT_ENABLED and self.ANTHROPIC_API_KEY == "":
            raise ConfigError(
                "Az ANTHROPIC_API_KEY környezeti változó kötelező, ha a "
                "MINUTES_AI_IMPORT_ENABLED engedélyezve van.", extra={})

    def _load_notification_config(self) -> None:
        # Értesítési inbox: az elemek átlátszatlan azonosítója (NOTIFICATION_KEY) és a tárolt tartalom
        # (cím, szöveg) AES-GCM titkosítása (NOTIFICATION_DATA_KEY) külön kulcsot kap.
        """Betölti az értesítési inbox kulcsait és megőrzési idejeit.

        Returns:
            None
        """
        self.NOTIFICATION_KEY: bytes = bytes.fromhex((os.getenv("NOTIFICATION_KEY") or ""))
        self.NOTIFICATION_DATA_KEY: bytes = bytes.fromhex((os.getenv("NOTIFICATION_DATA_KEY") or ""))
        # Az inbox-elemek legfeljebb ennyi napig élnek; a (felhasználó által) törölt elemek ennyi nap után
        # véglegesen törlődnek. Mindkettőt a CleanupScheduler takarítja.
        self.NOTIFICATION_INBOX_RETENTION_DAYS: int = int(
            os.getenv("NOTIFICATION_INBOX_RETENTION_DAYS") or "180")
        self.NOTIFICATION_INBOX_TRASH_DAYS: int = int(os.getenv("NOTIFICATION_INBOX_TRASH_DAYS") or "30")

    @staticmethod
    def _require_32_byte_keys(keys: dict[str, bytes]) -> None:
        """Megköveteli, hogy minden megadott kulcs pontosan 32 bájtos legyen.

        Args:
            keys (dict[str, bytes]): A környezeti változók neve és a beolvasott kulcs.

        Returns:
            None

        Raises:
            UnsafeOperationError: Ha legalább egy kulcs üres vagy nem 32 bájtos; az üzenet
                az összes hibás változó nevét felsorolja (a kulcsok értékét nem).
        """
        invalid = [name for name, key in keys.items() if len(key) != 32]
        if invalid:
            raise UnsafeOperationError(
                f"Hiányzó vagy hibás hosszúságú titkosítási kulcs: {', '.join(invalid)}. Mindegyik kötelező, és "
                "pontosan 32 bájtos (64 hexa karakteres) kulcs kell legyen. "
                "Generálás: python -c 'import secrets; print(secrets.token_hex(32))'", extra={})

    def _validate_encryption_keys(self) -> None:
        """Ellenőrzi a doménenkénti AES-GCM kulcsok meglétét és hosszát.

        Returns:
            None

        Raises:
            UnsafeOperationError: Ha valamelyik kulcs üres vagy nem 32 bájtos.
        """
        self._require_32_byte_keys({
            "GROUP_KEY": self.GROUP_KEY,
            "USER_KEY": self.USER_KEY,
            "ROLE_KEY": self.ROLE_KEY,
            "TOTP_KEY": self.TOTP_KEY,
            "TASK_KEY": self.TASK_KEY,
            "TASK_HISTORY_KEY": self.TASK_HISTORY_KEY,
            "FILESIDKEY": self.FILESIDKEY,
            "FOLDERIDKEY": self.FOLDERIDKEY,
            "POST_CATEGORY_KEY": self.POST_CATEGORY_KEY,
            "POST_KEY": self.POST_KEY,
            "MEETING_MINUTES_KEY": self.MEETING_MINUTES_KEY,
        })

    def _validate_notification_config(self) -> None:
        """Ellenőrzi az értesítési kulcsok hosszát/egyediségét és a megőrzési napok tartományát.

        Returns:
            None

        Raises:
            UnsafeOperationError: Ha a kulcs nem 32 bájtos, vagy a két kulcs azonos.
            ConfigError: Ha a napok értéke nincs 1 és 3650 között.
        """
        self._require_32_byte_keys({
            "NOTIFICATION_KEY": self.NOTIFICATION_KEY,
            "NOTIFICATION_DATA_KEY": self.NOTIFICATION_DATA_KEY,
        })
        if self.NOTIFICATION_KEY == self.NOTIFICATION_DATA_KEY:
            raise UnsafeOperationError(
                "A NOTIFICATION_KEY és a NOTIFICATION_DATA_KEY nem lehet azonos: külön kulcs kell az "
                "azonosítókhoz és a tárolt tartalomhoz.", extra={})
        for name, days in (("NOTIFICATION_INBOX_RETENTION_DAYS", self.NOTIFICATION_INBOX_RETENTION_DAYS),
                           ("NOTIFICATION_INBOX_TRASH_DAYS", self.NOTIFICATION_INBOX_TRASH_DAYS)):
            if not 1 <= days <= 3650:
                raise ConfigError(f"A(z) {name} környezeti változó értéke 1 és 3650 (nap) között kell legyen.", extra={"env_var": name, "value": days})

    def _validate_minutes_trash_config(self) -> None:
        """Ellenőrzi, hogy a kuka megőrzési idők legalább 1 naposak.

        Returns:
            None

        Raises:
            ConfigError: Ha valamelyik megőrzési idő 1-nél kisebb.
        """
        if not 1 <= self.FILES_AUDIT_RETENTION_DAYS <= 3650:
            raise ConfigError(
                "A FILES_AUDIT_RETENTION_DAYS környezeti változó értéke 1 és 3650 (nap) között kell legyen.", extra={})
        if self.POST_TRASH_RETENTION_DAYS < 1:
            raise ConfigError(
                "A POST_TRASH_RETENTION_DAYS környezeti változó értéke legalább 1 kell legyen.", extra={})
        if self.MINUTES_TRASH_RETENTION_DAYS < 1:
            raise ConfigError(
                "A MINUTES_TRASH_RETENTION_DAYS környezeti változó értéke legalább 1 kell legyen.", extra={})

    def _load_oauth_config(self) -> None:
        # OAuth 2.1 / MCP réteg. A Worf egyszerre authorization server és resource server,
        # ezért az issuer (iss) és a resource azonosító (aud / RFC 8707 resource) alapból
        # az API_URL-re esik vissza.
        """Betölti az OAuth 2.1 / MCP réteg beállításait (kibocsátó, TTL-ek, DCR, CIMD).

        Returns:
            None
        """
        self.OAUTH_ENABLED: bool = _parse_bool(os.getenv("OAUTH_ENABLED"), default=True)
        self.OAUTH_DCR_ENABLED: bool = _parse_bool(os.getenv("OAUTH_DCR_ENABLED"), default=True)
        # `or` (nem `os.getenv(key, default=...)`): a docker-compose `${OAUTH_ISSUER}`
        # substitution és az env-fájl "OAUTH_ISSUER =" (üresen hagyott, "alapból API_URL"
        # sablon-sor) a változót ÜRES STRINGKÉNT állítja be a konténerben, nem hiányzóként —
        # az `os.getenv` default paramétere csak hiányzó kulcsnál lépne életbe, üres értéknél
        # nem, így enélkül a resource/authorization_servers metaadat üresen szivárgott ki.
        self.OAUTH_ISSUER: str = os.getenv("OAUTH_ISSUER") or self.API_URL
        self.OAUTH_RESOURCE_URI: str = os.getenv("OAUTH_RESOURCE_URI") or self.API_URL
        # A Worf az OAUTH_RESOURCE_URI gyökér alatt KÉT védett erőforrást szolgál ki: a REST
        # API-t (bázis URI) és a /mcp MCP resource servert. RFC 8707 szerint mindkettő
        # legitim `resource`/`aud` célpont — enélkül a lista nélkül egy MCP kliens, amely a
        # sajátos `/mcp` URL-jét kéri resource-ként (gyakori kliensviselkedés, függetlenül
        # attól, mit hirdet a /.well-known/oauth-protected-resource `resource` mezője),
        # sikeresen kapna tokent, de a resource szerver (JWTTokenDecoded) audience-mismatch
        # miatt 401-re utasítaná el — pontosan ez történt élesben (lásd auth.log).
        self.OAUTH_VALID_RESOURCES: list[str] = [
            self.OAUTH_RESOURCE_URI,
            f"{self.OAUTH_RESOURCE_URI.rstrip('/')}/mcp",
        ]
        self.OAUTH_ACCESS_TOKEN_TTL_MINUTES: int = int(
            os.getenv("OAUTH_ACCESS_TOKEN_TTL_MINUTES", default=15))
        self.OAUTH_REFRESH_TOKEN_TTL_DAYS: int = int(
            os.getenv("OAUTH_REFRESH_TOKEN_TTL_DAYS", default=30))
        self.OAUTH_AUTH_CODE_TTL_SECONDS: int = int(
            os.getenv("OAUTH_AUTH_CODE_TTL_SECONDS", default=60))
        # DCR (RFC 7591) kliens-lifecycle: a CleanupScheduler ennyi nap után visszavonja
        # (soft-revoke) azokat a dinamikusan regisztrált klienseket, amelyek sosem jutottak
        # el a token kiadásig — védelem a kontrollálatlan `oauth_clients` tábla-növekedés ellen.
        self.OAUTH_DCR_CLIENT_IDLE_TTL_DAYS: int = int(
            os.getenv("OAUTH_DCR_CLIENT_IDLE_TTL_DAYS", default=14))
        # CIMD (Client ID Metadata Document, draft-parecki-oauth-client-id-metadata-document)
        # — 1. fázisú, IZOLÁLT modul (services/oauth/cimd.py); a client_validation.load_client()
        # jelenleg NEM hívja, semmilyen élő OAuth-flow-t nem érint. Lásd
        # docs/oauth_cimd_migration_terv_hu.md. Alapból KIKAPCSOLVA.
        self.OAUTH_CIMD_ENABLED: bool = _parse_bool(os.getenv("OAUTH_CIMD_ENABLED"), default=False)
        self.OAUTH_CIMD_CACHE_TTL_SECONDS: int = int(
            os.getenv("OAUTH_CIMD_CACHE_TTL_SECONDS", default=3600))
        self.OAUTH_CIMD_FETCH_TIMEOUT_SECONDS: int = int(
            os.getenv("OAUTH_CIMD_FETCH_TIMEOUT_SECONDS", default=3))
        self.OAUTH_CIMD_MAX_DOCUMENT_BYTES: int = int(
            os.getenv("OAUTH_CIMD_MAX_DOCUMENT_BYTES", default=65536))
        # A saját frontend és mobilapp client_id-i: az ő tokenjeik a saját alkalmazás jogaival bírnak
        # (munkamenetek kezelése, tartalék kódok, adatexport). Minden más kliens külső alkalmazás.
        self.OAUTH_FIRST_PARTY_CLIENT_IDS: frozenset[str] = _parse_client_ids(
            os.getenv("OAUTH_FIRST_PARTY_CLIENT_IDS"))
        # A Auth log level szintje adodd meg.
        self.AUTH_LOG_LEVEL:int = int(os.getenv("AUTH_LOG_LEVEL",default=26))

    def _validate_oauth_config(self) -> None:
        """Ellenőrzi az OAuth TTL tartományokat, a CIMD beállításokat és prod környezetben a HTTPS URL-eket.

        Returns:
            None

        Raises:
            ConfigError: Tartományon kívüli TTL érték esetén.
            UnsafeOperationError: ``prod`` környezetben nem HTTPS issuer/resource URI esetén.
        """
        if not 1 <= self.OAUTH_ACCESS_TOKEN_TTL_MINUTES <= 1440:
            raise ConfigError(
                "Az OAUTH_ACCESS_TOKEN_TTL_MINUTES értéke 1 és 1440 (perc) között kell legyen.", extra={})
        if self.OAUTH_REFRESH_TOKEN_TTL_DAYS < 1:
            raise ConfigError(
                "Az OAUTH_REFRESH_TOKEN_TTL_DAYS értéke legalább 1 (nap) kell legyen.", extra={})
        if not 10 <= self.OAUTH_AUTH_CODE_TTL_SECONDS <= 600:
            raise ConfigError(
                "Az OAUTH_AUTH_CODE_TTL_SECONDS értéke 10 és 600 (másodperc) között kell legyen.", extra={})
        if self.OAUTH_DCR_CLIENT_IDLE_TTL_DAYS < 1:
            raise ConfigError(
                "Az OAUTH_DCR_CLIENT_IDLE_TTL_DAYS értéke legalább 1 (nap) kell legyen.", extra={})
        self._validate_cimd_config()
        if self.ENV == "prod":
            for name, value in (("OAUTH_ISSUER", self.OAUTH_ISSUER),
                                ("OAUTH_RESOURCE_URI", self.OAUTH_RESOURCE_URI)):
                if not value.startswith("https://"):
                    raise UnsafeOperationError(
                        f"A {name} prod környezetben HTTPS URL kell legyen (jelenlegi: '{value}').", extra={"env_var": name})

    def _validate_cimd_config(self) -> None:
        """Ellenőrzi a CIMD gyorsítótár, időkorlát és dokumentumméret beállításait.

        Returns:
            None

        Raises:
            ConfigError: Ha valamelyik érték a megengedett tartományon kívül esik.
        """
        if self.OAUTH_CIMD_CACHE_TTL_SECONDS < 60:
            raise ConfigError(
                "Az OAUTH_CIMD_CACHE_TTL_SECONDS értéke legalább 60 (másodperc) kell legyen.", extra={})
        if not 1 <= self.OAUTH_CIMD_FETCH_TIMEOUT_SECONDS <= 30:
            raise ConfigError(
                "Az OAUTH_CIMD_FETCH_TIMEOUT_SECONDS értéke 1 és 30 (másodperc) között kell legyen.", extra={})
        if not 1024 <= self.OAUTH_CIMD_MAX_DOCUMENT_BYTES <= 1048576:
            raise ConfigError(
                "Az OAUTH_CIMD_MAX_DOCUMENT_BYTES értéke 1024 és 1048576 bájt között kell legyen.", extra={})

    def _validate_security_defaults(self) -> None:
        """Megtagadja az indulást, ha titkok az alapértelmezett (helyőrző) értéken maradtak.

        Returns:
            None

        Raises:
            UnsafeOperationError: Alapértelmezett ``DB_PASS``, ``AUTH_JWT_SECRET``,
                ``DATA_ENCRYPTION_KEY`` vagy ``DATA_ENCRYPTION_SALT`` esetén.
        """
        if self.DB_PASS == "secretpass":
            raise UnsafeOperationError(
                "Az adatbázis jelszó alapértelmezett értéken van. Kérlek, módosítsd a biztonság érdekében.", extra={})
        if self.AUTH_JWT_SECRET == "YOURJWTSECRETKEY":
            raise UnsafeOperationError(
                "Az Auth JWT SECRET key alapértelmezett értéken van. Kérlek, módosítsd a biztonság érdekében. ", extra={})
        if self.DATA_ENCRYPTION_KEY == "YOURDATAENCRYPTIONKEY":
            raise UnsafeOperationError(
                "A DATA_ENCRYPTION_KEY környezeti változó alapértelmezett értéken van. Kérlek, módosítsd a biztonság érdekében. ", extra={})
        if self.DATA_ENCRYPTION_SALT == bytes.fromhex("00"):
            raise UnsafeOperationError(
                "A DATA_ENCRYPTION_SALT környezeti változó alapértelmezett értéken van. Kérlek, módosítsd a biztonság érdekében.", extra={})

    def _validate_comms_config(self) -> None:
        """Ellenőrzi az Expo hozzáférési tokent és a ``SUPPORT_MAIL`` címet.

        Returns:
            None

        Raises:
            ConfigError: Ha az Expo fokozott biztonsági mód token nélkül van bekapcsolva.
            UnsafeOperationError: Hiányzó vagy érvénytelen formátumú ``SUPPORT_MAIL`` esetén.
        """
        if self.EXPO_ECHANCED_SECURITY_MODE and self.EXPO_ACCESS_TOKEN is None:
            raise ConfigError(
                "HIányzik a access token peddig bevan kapcsolva mód kérlek néze át újra ", extra={})
        if self.SUPPORT_MAIL is None or self.SUPPORT_MAIL == "":
            raise UnsafeOperationError(
                "A SUPPORT_MAIL környezeti változó kötelező, és nem lehet az alapértelmezett érték.", extra={})
        if not re.match(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$", self.SUPPORT_MAIL):
            raise UnsafeOperationError(
                "A SUPPORT_MAIL környezeti változó érvénytelen email címet tartalmaz.", extra={})

    def _validate_config_values(self) -> None:
        """Ellenőrzi az ENV, APP_DEBUG, DB_TYPE, JWT algoritmus és só értékeit.

        Returns:
            None

        Raises:
            UnsafeOperationError: Érvénytelen ``ENV``, ``APP_DEBUG`` vagy túl hosszú só.
            DatabaseError: Nem támogatott adatbázis típus esetén.
            ConfigError: Nem támogatott JWT algoritmus esetén.
        """
        if self.ENV not in ["dev", "pre", "prod"]:
            raise UnsafeOperationError(
                f"Az ENV környezeti változó érvénytelen értéket kapott ('{self.ENV}'). Engedélyezett értékek: dev, pre, prod.", extra={})
        if self.APP_DEBUG not in [True, False]:
            raise UnsafeOperationError(
                "Az APP_DEBUG környezeti változó érvénytelen értéken van. Használd a 'True' vagy 'False' értékeket.", extra={})
        if self.DB_TYPE not in self.APP_SUPPORT_DATABASE_TYPE:
            raise DatabaseError(
                f"Nem támogatott adatbázis típus. Támogatott típusok: {self.APP_SUPPORT_DATABASE_TYPE}", extra={})
        if self.AUTH_JWT_ALGORITHM not in self.APP_SUPPORT_JWT_ALGORITHM:
            raise ConfigError(
                f"Nem támogatott JWT algoritmus lett megadva. Támogatott típusok: {self.APP_SUPPORT_JWT_ALGORITHM}", extra={})
        if len(self.DATA_ENCRYPTION_SALT) >= 128:
            raise UnsafeOperationError(
                "A DATA_ENCRYPTION_SALT környezeti változó érvénytelen értéken van. Kérlek, módosítsd a biztonság érdekében.", extra={})
        self._validate_comms_config()

    def _validate_all(self) -> None:
        """Lefuttatja az összes konfigurációs ellenőrzést.

        Returns:
            None

        Raises:
            UnsafeOperationError: Biztonsági szempontból elfogadhatatlan beállításnál.
            ConfigError: Érvénytelen vagy hiányzó beállításnál.
            DatabaseError: Nem támogatott adatbázis típusnál.
        """
        self._validate_security_defaults()
        self._validate_config_values()
        self._validate_encryption_keys()
        self._validate_oauth_config()
        self._validate_minutes_ai_config()
        self._validate_minutes_trash_config()
        self._validate_notification_config()
        self._validate_audit_config()
        self._validate_login_protection_config()

    def _validate_login_protection_config(self) -> None:
        """A belépésvédelem a `BAN_HMAC_KEY` megadásával kapcsol be; hibás kulccsal nem indul az app.

        Raises:
            ConfigError: Nem 64 hexa karakteres kulcsnál, vagy ha az azonos az audit IP-kulccsal.
        """
        if not self.BAN_HMAC_KEY:
            return
        if not re.fullmatch(r"[0-9a-fA-F]{64}", self.BAN_HMAC_KEY):
            raise ConfigError("BAN_HMAC_KEY 64 hexa karakteres kulcs kell legyen.", extra={})
        if self.BAN_HMAC_KEY == self.AUDIT_IP_HMAC_KEY:
            raise ConfigError("BAN_HMAC_KEY nem lehet azonos az AUDIT_IP_HMAC_KEY kulccsal.", extra={})

    def _load_audit_config(self) -> None:
        # Alapból kikapcsolva: éles adat csak a jogi feltételek után kerülhet bele (lásd scripts/audit_schema.sql).
        self.AUDIT_ENABLED: bool = _parse_bool(os.getenv("AUDIT_ENABLED"), default=False)
        self.AUDIT_IP_PUBLIC_KEY: str = os.getenv("AUDIT_IP_PUBLIC_KEY", "")
        self.AUDIT_IP_HMAC_KEY: str = os.getenv("AUDIT_IP_HMAC_KEY", "")
        self.AUDIT_IP_KEY_VERSION: int = int(os.getenv("AUDIT_IP_KEY_VERSION", "1"))
        self.AUDIT_READER_DB_USER: str = os.getenv("AUDIT_READER_DB_USER", "")
        self.AUDIT_READER_DB_PASS: str = os.getenv("AUDIT_READER_DB_PASS", "")
        self.BAN_HMAC_KEY: str = os.getenv("BAN_HMAC_KEY", "")
        self.LOGIN_BAN_ACCOUNT_THRESHOLD: int = int(os.getenv("LOGIN_BAN_ACCOUNT_THRESHOLD", "20"))

    def _validate_audit_config(self) -> None:
        """Bekapcsolt auditnál kötelező az IP-kulcs, és az app nem kaphatja meg a többi folyamat titkát.

        Raises:
            ConfigError: Hiányzó vagy hibás kulcsnál, nem PostgreSQL adatbázisnál.
            UnsafeOperationError: Ha az app környezetében privát vagy pecsételő kulcs van.
        """
        if not self.AUDIT_ENABLED:
            return
        for name in ("AUDIT_IP_PUBLIC_KEY", "AUDIT_IP_HMAC_KEY"):
            if not re.fullmatch(r"[0-9a-fA-F]{64}", getattr(self, name)):
                raise ConfigError(
                    f"{name} 64 hexa karakteres kulcs kell legyen (python -m audit_jobs.crypto).", extra={})
        if self.DB_TYPE != "postgresql":
            raise ConfigError("Az audit napló csak PostgreSQL-lel működik.", extra={})
        leaked = [name for name in ("AUDIT_IP_PRIVATE_KEY", "AUDIT_SEAL_KEY") if os.getenv(name)]
        if leaked:
            raise UnsafeOperationError(
                f"Az app nem kaphatja meg ezeket a titkokat: {', '.join(leaked)}", extra={})


config = Config()
