from db.session import SessionLocal
import models.security.account_security_logs_model.account_security_logs_model as AccountSecurityLogsModel
from models.security.account_security_logs_model.accountsecuritylogsaction import AccountSecurityLogsAction
from models.security.account_security_logs_model.accountsecuritylogsreason import AccountSecurityLogsReason
from models.security.account_security_logs_model.accountsecuritylogstype import AccountSecurityLogsType
from sqlalchemy.exc import SQLAlchemyError
from core.config import config
from core.errorhandel import DatabaseRecordError
from utils import CheckUserIdExists
from enum import Enum
from uuid import UUID
from typing import Literal


class AccountSecurityLogsService():
    """Fiókbiztonsági audit-bejegyzés rögzítése az adatbázisba.

    Példányosítás után hívható (``__call__``): ellenőrzi a felhasználót és az
    enum kulcsokat, majd menti a bejegyzést.

    Attributes:
        ip (str): A kliens IP-címe.
        user_id (str): A felhasználó UUID azonosítója szövegként.
        action (str): Az ``AccountSecurityLogsAction`` tag neve.
        reason (str): Az ``AccountSecurityLogsReason`` tag neve.
        type (str): Az ``AccountSecurityLogsType`` tag neve.
    """

    def __init__(self, ip: str, user_id: str, action: str, reason: str, type: str) -> None:
        """Eltárolja a naplóbejegyzés adatait.

        Args:
            ip (str): A kliens IP-címe.
            user_id (str): A felhasználó UUID azonosítója szövegként.
            action (str): Az ``AccountSecurityLogsAction`` enum tag neve.
            reason (str): Az ``AccountSecurityLogsReason`` enum tag neve.
            type (str): Az ``AccountSecurityLogsType`` enum tag neve.

        Returns:
            None
        """
        self.ip = ip
        self.user_id = user_id
        self.action = action
        self.reason = reason
        self.type = type

    def __call__(self) -> Literal[True] | None:
        """Érvényesíti a bemenetet és rögzíti a biztonsági naplóbejegyzést.

        Returns:
            Literal[True] | None: ``True`` sikeres mentéskor; ``None``, ha a
            felhasználó nem létezik vagy valamelyik enum kulcs érvénytelen.

        Raises:
            DatabaseRecordError: Adatbázis-hiba esetén.
        """
        # Bekapcsolt audit naplónál ezeket az eseményeket az rögzíti; a régi táblába nem írunk tovább.
        if config.AUDIT_ENABLED:
            return None
        self.user_id_exists = CheckUserIdExists(UUID(self.user_id))
        if self.user_id_exists:
            action = self.__check_enum(AccountSecurityLogsAction, self.action)
            if isinstance(action, Enum):
                reason = self.__check_enum(AccountSecurityLogsReason, self.reason)
                if isinstance(reason, Enum):
                    type = self.__check_enum(AccountSecurityLogsType, self.type)
                    if isinstance(type, Enum):
                        return self.__record_database(action=action, reason=reason, log_type=type)

    def __check_enum(self, enum: type[Enum], key: str) -> Enum | None:
        """Név alapján megkeres egy enum tagot.

        Args:
            enum (type[Enum]): A vizsgált enum osztály.
            key (str): A keresett tag neve.

        Returns:
            Enum | None: A tag, vagy ``None`` ha nem létezik.
        """
        return enum.__members__.get(key)

    def __record_database(self, action: Enum, reason: Enum, log_type: Enum) -> Literal[True] | None:
        """Elmenti a naplóbejegyzést az adatbázisba.

        Args:
            action (Enum): A rögzítendő esemény (``AccountSecurityLogsAction``).
            reason (Enum): Az esemény oka (``AccountSecurityLogsReason``).
            log_type (Enum): Az esemény típusa (``AccountSecurityLogsType``).

        Returns:
            Literal[True] | None: ``True`` sikeres mentés esetén.

        Raises:
            DatabaseRecordError: Ha az SQLAlchemy mentés hibázik.
        """
        try:
            with SessionLocal() as Session:
                new_security_log = AccountSecurityLogsModel.AccountSecurityLogs(
                    ip_address=None,  # GDPR: nyílt IP-t nem tárolunk
                    user_id=UUID(self.user_id),
                    action=action,
                    reason=reason,
                    type=log_type

                )
                Session.add(new_security_log)
                Session.commit()
                return True
        except SQLAlchemyError as e:
            raise DatabaseRecordError(ip=self.ip, message="Adatbázishiba a fiókbiztonsági napló mentésekor.", extra={"error_type": type(e).__name__, "error_message": str(e)})
