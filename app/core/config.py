import os
from .errorhandel import UnsafeOperationError, DatabaseError, ConfigError
import pytz
import re


def _parse_bool(value: str | bool | None, default: bool = False) -> bool:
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
    def __init__(self) -> None:
        try:
            self.APP_SUPPORT_DATABASE_TYPE: list[str] = ["postgresql", "mariadb", "mysql"]
            self.APP_SUPPORT_JWT_ALGORITHM: list[str] = ["HS256", "HS384", "HS512"]
            self.ENV: str = os.getenv("ENV", default="dev")
            self.LOAD_DEFAULT_CONFIG = _parse_bool(
                os.getenv("LOAD_DEFAULT_CONFIG"),
                default=True)  # SECURITY FIX: VULN-006
            self.APP_NAME: str = os.getenv("APP_NAME", default="Worf")
            self.APP_PORT: int = int(os.getenv(key="APP_PORT", default=6060))
            self.APP_DEBUG: bool = _parse_bool(
                os.getenv(
                    key="APP_DEBUG"),
                default=False)  # SECURITY FIX: VULN-006
            self.WORF_AUTH: bool = _parse_bool(
                os.getenv(
                    key="WORF_AUTH"),
                default=True)  # SECURITY FIX: VULN-006
            self.DB_TYPE: str = os.getenv("DB_TYPE", "PostgresSQL").lower()
            self.DB_HOST = os.getenv(key="DB_HOST", default="db")
            self.DB_PORT: int = int(os.getenv(key="DB_PORT", default=3306))
            self.DB_USER = os.getenv(key="DB_USER", default="worf-user")
            self.DB_PASS = os.getenv(key="DB_PASS", default="secretpass")
            self.DB_NAME = os.getenv(key="DB_NAME", default="worf")
            self.MAIL: bool = _parse_bool(
                os.getenv(
                    key="MAIL"),
                default=False)  # SECURITY FIX: VULN-006
            self.SUPPORT_MAIL: str | None = os.getenv(key="SUPPORT_MAIL", default=None)
            self.Timezone = os.getenv("TimeZone", default="Europe/Budapest")
            self.Timezone_OBJ = pytz.timezone(self.Timezone)
            self.TELEGRAM: bool = _parse_bool(
                os.getenv(
                    key="TELEGRAM"),
                default=False)  # SECURITY FIX: VULN-006
            self.DOMAIN: str = os.getenv(key="Domain", default="localhost")
            self.SSL: bool = _parse_bool(
                os.getenv(
                    key="SSL"),
                default=False)  # SECURITY FIX: VULN-006
            self.AUTH_JWT_SECRET: str = os.getenv("AUTH_JWT_SECRET", "YOURJWTSECRETKEY")
            self.AUTH_JWT_ALGORITHM: str = os.getenv("AUTH_JWT_ALGORITHM", "HS256").upper()
            self.EXPO_ECHANCED_SECURITY_MODE: bool = _parse_bool(
                os.getenv("EXPO_ECHANCED_SECURITY_MODE"), default=True)  # SECURITY FIX: VULN-006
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
            self.TASK_HISTORY_KEY: bytes = bytes.fromhex((os.getenv("TASK_HISTORY_KEY") or ""))
            self.POST_CATEGORY_KEY: bytes = bytes.fromhex((os.getenv("POST_CATEGORY_KEY") or ""))
            self.POST_KEY: bytes = bytes.fromhex((os.getenv("POST_KEY") or ""))
            # --- Object Storage (S3-compatible: MinIO / AWS S3 / Cloudflare R2) ---
            self.STORAGE_PROVIDER: str = os.getenv("STORAGE_PROVIDER", "minio").lower()
            self.MINIO_ACCESS_KEY: str = os.getenv(
                "MINIO_ACCESS_KEY", os.getenv(
                    "MINIO_ROOT_USER", ""))  # SECURITY FIX: VULN-009
            self.MINIO_SECRET_KEY: str = os.getenv(
                "MINIO_SECRET_KEY", os.getenv(
                    "MINIO_ROOT_PASSWORD", ""))  # SECURITY FIX: VULN-009
            self.MINIO_ROOT_USER: str = self.MINIO_ACCESS_KEY
            self.MINIO_ROOT_PASSWORD: str = self.MINIO_SECRET_KEY
            self.MINIO_ENDPOINT: str = os.getenv("MINIO_ENDPOINT", "http://127.0.0.1:9000").strip()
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
            self.SENTRY_ENABLED: bool = _parse_bool(
                os.getenv("SENTRY_ENABLED"),
                default=False)  # SECURITY FIX: VULN-006
            self.SENTRY_DSN: str = os.getenv("SENTRY_DSN", "")
            self.SENTRY_TRACES_SAMPLE_RATE: float = float(
                os.getenv("SENTRY_TRACES_SAMPLE_RATE", default=1.0))
            self.SENTRY_SEND_DEFAULT_PII: bool = _parse_bool(
                os.getenv("SENTRY_SEND_DEFAULT_PII"),
                default=False)  # SECURITY FIX: VULN-006
            if self.SENTRY_ENABLED is True and self.SENTRY_DSN == "":
                raise ConfigError(
                    f"A SENTRY_DSN környezeti változó kötelező, ha a SENTRY engedélyezve van.")
            if self.SENTRY_TRACES_SAMPLE_RATE not in [0.0, 1.0]:
                raise ConfigError(
                    f"A SENTRY_TRACES_SAMPLE_RATE környezeti változó érvénytelen értéken van. Kérlek, módosítsd a biztonság érdekében. ({
                        self.SENTRY_TRACES_SAMPLE_RATE})")
            if self.SENTRY_SEND_DEFAULT_PII not in [True, False]:
                raise ConfigError(
                    f"A SENTRY_SEND_DEFAULT_PII környezeti változó érvénytelen értéken van. Kérlek, módosítsd a biztonság érdekében. ({
                        self.SENTRY_SEND_DEFAULT_PII})")
            if self.SSL is True:
                self.SSL_COUNTRY_NAME: str = os.getenv(key="SSL_COUNTRY_NAME", default="HU")
                self.SSL_ORGANIZATION_NAME: str = os.getenv(
                    key="SSL_ORGANIZATION_NAME", default="Worf App")
                self.SSL_COMMON_NAME: str = os.getenv(key="SSL_COMMON_NAME", default="localhost")
                self.SSL_IPv4_ADDRESS: str = os.getenv(
                    key="SSL_ipaddress_ipv4", default="127.0.0.1")
                self.SSL_IPv6_ADDRESS: str = os.getenv(key="SSL_ipaddress_ipv6", default="::1")
                self.SSL_AUTO_MODE: bool = _parse_bool(
                    os.getenv(
                        key="SSL_AUTO_MODE"),
                    default=True)  # SECURITY FIX: VULN-006
            if self.MAIL is True:
                self.MAIL_DEBUG: bool = _parse_bool(
                    os.getenv(
                        key="MAIL_DEBUG"),
                    default=False)  # SECURITY FIX: VULN-006
                self.MAIL_DRIVER: str = os.getenv(key="MAIL_DRIVER", default="smtp")
                self.MAIL_HOST: str = os.getenv(key="MAIL_HOST", default="smtp.gmail.com")
                self.MAIL_PORT: int = int(os.getenv(key="MAIL_PORT", default=587))
                self.MAIL_USERNAME: str = str(os.getenv(key="MAIL_USERNAME"))
                self.MAIL_PASSWORD: str = str(os.getenv(key="MAIL_PASSWORD"))
                self.MAIL_ENCRYPTION: bool = _parse_bool(
                    os.getenv(
                        key="MAIL_ENCRYPTION"),
                    default=True)  # SECURITY FIX: VULN-006
                self.MAIL_FROM_ADDRESS: str = str(os.getenv(key="MAIL_FROM_ADDRESS"))
                self.MAIL_FROM_NAME: str = os.getenv(key="MAIL_FROM_NAME", default="Worf App")
                if self.MAIL_USERNAME == "" or self.MAIL_FROM_ADDRESS == "":
                    raise UnsafeOperationError(
                        "A MAIL_USERNAME és MAIL_FROM_ADDRESS környezeti változók kötelezőek, ha a MAIL engedélyezve van.")
                if self.MAIL_DRIVER not in ["smtp"]:
                    raise UnsafeOperationError(
                        "Érvénytelen MAIL_DRIVER érték. Jelenleg csak az 'smtp' támogatott.")
                if self.MAIL_ENCRYPTION != True:
                    raise UnsafeOperationError(
                        "Érvénytelen MAIL_ENCRYPTION ki van kapcsolva érdemes használni.")
                if self.MAIL_HOST == "" or self.MAIL_PORT == 0:
                    raise UnsafeOperationError(
                        "A MAIL_HOST és MAIL_PORT környezeti változók kötelezőek, ha a MAIL engedélyezve van.")
                if self.MAIL_PASSWORD == "":
                    raise ConfigError(
                        "A MAIL_PASSWORD környezeti változó kötelező, ha a MAIL engedélyezve van.")
            if self.TELEGRAM == True:
                self.TELEGRAM_BOT_KEY: str = str(os.getenv(key="TELEGRAM_BOT_KEY", default=""))
                if self.TELEGRAM_BOT_KEY == "":
                    raise ConfigError(
                        "A TELEGRAM_BOT_KEY környezeti változó kötelező, ha a TELEGRAM engedélyezve van.")
            if self.EXPO_ECHANCED_SECURITY_MODE == True:
                self.EXPO_ACCESS_TOKEN = os.getenv("EXPO_ACCESS_TOKEN", default=None)
            # Validation
            if self.DB_PASS == "secretpass":
                raise UnsafeOperationError(
                    f"Az adatbázis jelszó alapértelmezett értéken van. Kérlek, módosítsd a biztonság érdekében. ")
            if self.ENV not in ["dev", "pre", "prod"]:
                raise UnsafeOperationError(
                    f"Az ENV környezeti változó érvénytelen értéket kapott ('{
                        self.ENV}'). Engedélyezett értékek: dev, pre, prod.")
            if self.APP_DEBUG not in [True, False]:
                raise UnsafeOperationError(
                    "Az APP_DEBUG környezeti változó érvénytelen értéken van. Használd a 'True' vagy 'False' értékeket.")
            if self.AUTH_JWT_SECRET == "YOURJWTSECRETKEY":
                raise UnsafeOperationError(
                    "Az Auth JWT SECRET key alapértelmezett értéken van. Kérlek, módosítsd a biztonság érdekében. ")
            if self.DB_TYPE not in self.APP_SUPPORT_DATABASE_TYPE:
                raise DatabaseError(
                    f"Nem támogatott adatbázis típus. Támogatott típusok: {
                        self.APP_SUPPORT_DATABASE_TYPE}")
            if self.AUTH_JWT_ALGORITHM not in self.APP_SUPPORT_JWT_ALGORITHM:
                raise ConfigError(
                    f"Nem támogatott JWT algoritmus lett megadva. Támogatott típusok: {
                        self.APP_SUPPORT_JWT_ALGORITHM}")
            if self.EXPO_ECHANCED_SECURITY_MODE and self.EXPO_ACCESS_TOKEN is None:
                raise ConfigError(
                    "HIányzik a access token peddig bevan kapcsolva mód kérlek néze át újra ")
            if self.SUPPORT_MAIL is None or self.SUPPORT_MAIL == "":
                raise UnsafeOperationError(
                    "A SUPPORT_MAIL környezeti változó kötelező, és nem lehet az alapértelmezett érték.")
            if not re.match(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$", self.SUPPORT_MAIL):
                raise UnsafeOperationError(
                    "A SUPPORT_MAIL környezeti változó érvénytelen email címet tartalmaz.")
            if self.DATA_ENCRYPTION_KEY == "YOURDATAENCRYPTIONKEY":
                raise UnsafeOperationError(
                    "A DATA_ENCRYPTION_KEY környezeti változó alapértelmezett értéken van. Kérlek, módosítsd a biztonság érdekében. ")
            if len(self.DATA_ENCRYPTION_SALT) >= 128:
                raise UnsafeOperationError(
                    "A DATA_ENCRYPTION_SALT környezeti változó érvénytelen értéken van. Kérlek, módosítsd a biztonság érdekében.")
            if self.DATA_ENCRYPTION_SALT == bytes.fromhex("00"):
                raise UnsafeOperationError(
                    "A DATA_ENCRYPTION_SALT környezeti változó alapértelmezett értéken van. Kérlek, módosítsd a biztonság érdekében.")
        except ValueError as ve:
            raise UnsafeOperationError(f"Hibás konfigurációs érték: {ve}")


config = Config()
