import datetime
from core import config
from db.base import Base
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import UUID, ForeignKey, TIMESTAMP, String, Boolean
from enum import Enum
from sqlalchemy import Enum as SqlEnum
import uuid6
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from models.user_model import User

class AccuntSecurityLogsAction(Enum):
    LOGIN_SUCCESS = "LOGIN_SUCCESS"
    LOGIN_FAILED = "LOGIN_FAILED"
    LOGOUT_SUCCESS = "LOGOUT_SUCCESS"
    LOGOUT_FAILED = "LOGOUT_FAILED"
    TWO_FACTOR_AUTHENTICATION_FAILED = "TWO_FACTOR_AUTHENTICATION_FAILED"
    TWO_FACTOR_AUTHENTICATION_SUCCESS = "TWO_FACTOR_AUTHENTICATION_SUCCESS"
    TWO_FACTOR_AUTHENTICATION_ENABLED = "TWO_FACTOR_AUTHENTICATION_ENABLED"
    TWO_FACTOR_AUTHENTICATION_DISABLED = "TWO_FACTOR_AUTHENTICATION_DISABLED"
    LOCK_ACCOUNT = "LOCK_ACCOUNT"
    UNLOCK_ACCOUNT = "UNLOCK_ACCOUNT"
    FORGOT_PASSWORD = "FORGOT_PASSWORD"
    FORGOT_PASSWORD_SUCCESS = "FORGOT_PASSWORD_SUCCESS"
    FORGOT_PASSWORD_FAILED = "FORGOT_PASSWORD_FAILED"
    FORGOT_PASSWORD_RESET_REQUEST = "FORGOT_PASSWORD_RESET_REQUEST"
    FORGOT_PASSWORD_RESET_SUCCESS = "FORGOT_PASSWORD_RESET_SUCCESS"
    FORGOT_PASSWORD_RESET_FAILED = "FORGOT_PASSWORD_RESET_FAILED"
    CHANGE_PASSWORD_REQUEST = "CHANGE_PASSWORD_REQUEST"
    CHANGE_PASSWORD_FAILED = "CHANGE_PASSWORD_FAILED"
    CHANGE_PASSWORD_SUCCESS = "CHANGE_PASSWORD_SUCCESS"
    CHANGE_EMAIL_REQUEST = "CHANGE_EMAIL_REQUEST"
    CHANGE_EMAIL_SUCCESS = "CHANGE_EMAIL_SUCCESS"
    CHANGE_EMAIL_FAILED = "CHANGE_EMAIL_FAILED"
    CHANGE_USERNAME = "CHANGE_USERNAME"
    CHANGE_USERNAME_SUCCESS = "CHANGE_USERNAME_SUCCESS"
    CHANGE_USERNAME_FAILED = "CHANGE_USERNAME_FAILED"

class AccountSecurityLogsReason(str, Enum):
    # Password (jelszó policy/validáció)
    INCORRECT_PASSWORD_MIN_LENGTH = "INCORRECT_PASSWORD_MIN_LENGTH"  # amikor a jelszó hossza < min_length
    INCORRECT_PASSWORD_MIN_LOWERCASE = "INCORRECT_PASSWORD_MIN_LOWERCASE"  # amikor nincs elég kisbetű (a-z) a policy szerint
    INCORRECT_PASSWORD_MIN_UPPERCASE = "INCORRECT_PASSWORD_MIN_UPPERCASE"  # amikor nincs elég nagybetű (A-Z) a policy szerint
    INCORRECT_PASSWORD_MIN_DIGITS = "INCORRECT_PASSWORD_MIN_DIGITS"  # amikor nincs elég számjegy (0-9) a policy szerint
    INCORRECT_PASSWORD_MIN_SYMBOLS = "INCORRECT_PASSWORD_MIN_SYMBOLS"  # amikor nincs elég szimbólum (pl. !@#$) a policy szerint
    INCORRECT_PASSWORD_POLICY = "INCORRECT_PASSWORD_POLICY"  # amikor a policy sérül, de nincs specifikusabb ok (vagy több szabály is sérül egyszerre)

    # Two Factor Authentication (2FA / MFA)
    INCORRECT_TWO_FACTOR_AUTHENTICATION = "INCORRECT_TWO_FACTOR_AUTHENTICATION"  # általános 2FA hiba (ha nem tudod pontosítani, vagy több hiba egyszerre)
    INCORRECT_TWO_FACTOR_AUTHENTICATION_CODE = "INCORRECT_TWO_FACTOR_AUTHENTICATION_CODE"  # a megadott 2FA kód nem egyezik a várt értékkel (de nem expired/used)
    INCORRECT_TWO_FACTOR_AUTHENTICATION_CODE_EXPIRED = "INCORRECT_TWO_FACTOR_AUTHENTICATION_CODE_EXPIRED"  # a 2FA kód TTL lejárt (időablakon kívül)
    INCORRECT_TWO_FACTOR_AUTHENTICATION_CODE_USED = "INCORRECT_TWO_FACTOR_AUTHENTICATION_CODE_USED"  # a 2FA kód már fel lett használva / egyszer használatos (replay)
    INCORRECT_TWO_FACTOR_AUTHENTICATION_CODE_INVALID = "INCORRECT_TWO_FACTOR_AUTHENTICATION_CODE_INVALID"  # a kód formátuma érvénytelen (nem szám, rossz hossz, nem parse-olható)
    INCORRECT_TWO_FACTOR_AUTHENTICATION_CODE_INVALID_EXPIRED = "INCORRECT_TWO_FACTOR_AUTHENTICATION_CODE_INVALID_EXPIRED"  # egyszerre invalid formátum + expired állapot (ha így jelented vissza)
    INCORRECT_TWO_FACTOR_AUTHENTICATION_CODE_INVALID_USED = "INCORRECT_TWO_FACTOR_AUTHENTICATION_CODE_INVALID_USED"  # invalid formátum + már used (ritka, de előfordulhat egységes kezelőnél)
    INCORRECT_TWO_FACTOR_AUTHENTICATION_CODE_INVALID_EXPIRED_USED = "INCORRECT_TWO_FACTOR_AUTHENTICATION_CODE_INVALID_EXPIRED_USED"  # invalid + expired + used (csak ha tényleg egyszerre trackeled)

    # Forgot Password (jelszó visszaállítás)
    INCORRECT_FORGOT_PASSWORD = "INCORRECT_FORGOT_PASSWORD"  # általános “forgot password” hiba (pl. a flow sérült, hiányzó mezők, nem lehet pontosítani)
    INCORRECT_FORGOT_PASSWORD_TOKEN = "INCORRECT_FORGOT_PASSWORD_TOKEN"  # token gond általánosan (ha nincs részletezve: invalid/expired/used)
    INCORRECT_FORGOT_PASSWORD_TOKEN_EXPIRED = "INCORRECT_FORGOT_PASSWORD_TOKEN_EXPIRED"  # reset token lejárt (TTL)
    INCORRECT_FORGOT_PASSWORD_TOKEN_USED = "INCORRECT_FORGOT_PASSWORD_TOKEN_USED"  # reset token már felhasznált / revoked / egyszer használatos
    INCORRECT_FORGOT_PASSWORD_TOKEN_INVALID = "INCORRECT_FORGOT_PASSWORD_TOKEN_INVALID"  # token hibás (signature mismatch, nem található, rossz formátum, manipulált)

    # Change Password (jelszó módosítás / megerősítő token)
    INCORRECT_CHANGE_PASSWORD = "INCORRECT_CHANGE_PASSWORD"  # általános hiba jelszó változtatásnál (pl. hibás régi jelszó, hiányzó adat, nem pontosítod)
    INCORRECT_CHANGE_PASSWORD_TOKEN = "INCORRECT_CHANGE_PASSWORD_TOKEN"  # token gond általánosan (ha nincs részletezve)
    INCORRECT_CHANGE_PASSWORD_TOKEN_EXPIRED = "INCORRECT_CHANGE_PASSWORD_TOKEN_EXPIRED"  # change-password token lejárt
    INCORRECT_CHANGE_PASSWORD_TOKEN_USED = "INCORRECT_CHANGE_PASSWORD_TOKEN_USED"  # change-password token már felhasznált / revoked
    INCORRECT_CHANGE_PASSWORD_TOKEN_INVALID = "INCORRECT_CHANGE_PASSWORD_TOKEN_INVALID"  # change-password token hibás / manipulált / nem található
    INCORRECT_CHANGE_PASSWORD_TOKEN_INVALID_EXPIRED = "INCORRECT_CHANGE_PASSWORD_TOKEN_INVALID_EXPIRED"  # ha egyszerre invalid + expired állapotot adsz vissza
    INCORRECT_CHANGE_PASSWORD_TOKEN_INVALID_USED = "INCORRECT_CHANGE_PASSWORD_TOKEN_INVALID_USED"  # ha invalid + used állapotot is jelentesz (ritka)

    # Change Email (e-mail módosítás / megerősítő token)
    INCORRECT_CHANGE_EMAIL = "INCORRECT_CHANGE_EMAIL"  # általános e-mail csere hiba (pl. új email tiltott, már foglalt, nincs jogosultság)
    INCORRECT_CHANGE_EMAIL_TOKEN = "INCORRECT_CHANGE_EMAIL_TOKEN"  # token gond általánosan
    INCORRECT_CHANGE_EMAIL_TOKEN_EXPIRED = "INCORRECT_CHANGE_EMAIL_TOKEN_EXPIRED"  # e-mail csere token lejárt
    INCORRECT_CHANGE_EMAIL_TOKEN_USED = "INCORRECT_CHANGE_EMAIL_TOKEN_USED"  # e-mail csere token már felhasznált / revoked
    INCORRECT_CHANGE_EMAIL_TOKEN_INVALID = "INCORRECT_CHANGE_EMAIL_TOKEN_INVALID"  # token hibás / manipulált / nem található
    INCORRECT_CHANGE_EMAIL_TOKEN_INVALID_EXPIRED = "INCORRECT_CHANGE_EMAIL_TOKEN_INVALID_EXPIRED"  # invalid + expired kombináció, ha így kezeled
    INCORRECT_CHANGE_EMAIL_TOKEN_INVALID_USED = "INCORRECT_CHANGE_EMAIL_TOKEN_INVALID_USED"  # invalid + used kombináció, ha így kezeled

    # Change Username (felhasználónév módosítás / megerősítő token)
    INCORRECT_CHANGE_USERNAME = "INCORRECT_CHANGE_USERNAME"  # általános username csere hiba (pl. foglalt, tiltott minta, nincs jogosultság)
    INCORRECT_CHANGE_USERNAME_TOKEN = "INCORRECT_CHANGE_USERNAME_TOKEN"  # token gond általánosan
    INCORRECT_CHANGE_USERNAME_TOKEN_EXPIRED = "INCORRECT_CHANGE_USERNAME_TOKEN_EXPIRED"  # username csere token lejárt
    INCORRECT_CHANGE_USERNAME_TOKEN_USED = "INCORRECT_CHANGE_USERNAME_TOKEN_USED"  # username csere token már felhasznált / revoked
    INCORRECT_CHANGE_USERNAME_TOKEN_INVALID = "INCORRECT_CHANGE_USERNAME_TOKEN_INVALID"  # token hibás / manipulált / nem található
    INCORRECT_CHANGE_USERNAME_TOKEN_INVALID_EXPIRED = "INCORRECT_CHANGE_USERNAME_TOKEN_INVALID_EXPIRED"  # invalid + expired kombináció, ha így kezeled
    INCORRECT_CHANGE_USERNAME_TOKEN_INVALID_USED = "INCORRECT_CHANGE_USERNAME_TOKEN_INVALID_USED"  # invalid + used kombináció, ha így kezeled

    # SECURITY / Abuse / Risk
    NON_REAL_IP_ADDRESS_USED = "NON_REAL_IP_ADDRESS_USED"  # ha proxy/VPN/Tor/hosting/“datacenter IP” detektált (vagy IP reputáció alapján gyanús)
    LOCKED_ACCOUNT_LOGIN_TRIED = "LOCKED_ACCOUNT_LOGIN_TRIED"  # ha lockolt fiókkal próbálnak bejelentkezni (akár helyes jelszóval is)

class AccountSecurityLogsType(Enum):
    INFO = "INFO" # ártalmatlan, csak audit (pl. beállítás megnyitva)
    NOTICE = "NOTICE" #fontosabb, de nem gyanús (pl. e-mail megerősítés elküldve)
    SUCCESS = "SUCCESS" # sikeres biztonsági esemény (login oké, jelszó csere oké)
    WARNING = "WARNING" # gyanús, de nem tiltunk (pl. sok sikertelen login)
    ERROR = "ERROR" # rendszer/validációs hiba (pl. token ellenőrzés hiba)
    ALERT = "ALERT" # komoly biztonsági gyanú (pl. új eszköz + új ország)
    CRITICAL = "CRITICAL" # azonnali beavatkozás kéne
    BLOCK = "BLOCK" #tiltás / akció végrehajtva

class AccountSecurityLogs(Base):
    __tablename__ = "account_security_logs"

    id: Mapped[str] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid6.uuid7)
    user_id: Mapped[str|None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id",ondelete="SET NULL"),nullable=True, default=None)
    created_at: Mapped[float] = mapped_column(TIMESTAMP,nullable=False,default=datetime.datetime.now(config.Timezone_OBJ).timestamp())
    ip_address: Mapped[str] = mapped_column(String(255),nullable=False)
    reason: Mapped[str] = mapped_column(String(255),nullable=False)
    action: Mapped[str] = mapped_column(String(255),nullable=False)
    type: Mapped[str] = mapped_column(String(255),nullable=False)
    user: Mapped["User"] = relationship("User", back_populates="account_security_logs")