from services.audit import writer as audit
from services.audit.actions import AuditAction
import datetime
from uuid import UUID

from sqlalchemy.exc import IntegrityError

from core import DatabaseRecordError, config, logger
from db.session import SessionLocal
from models import push_tokens_model
from services.notifiers.Push.token_format import EnsureExpoToken


class PushRegister:
    """Eszköz push tokenjének regisztrálása a felhasználóhoz.

    A token az eszközt azonosítja, és a mobilalkalmazás minden indításkor elküldheti, ezért a már ismert token
    nem hiba: újra aktív lesz, és ahhoz a felhasználóhoz kerül, aki most be van jelentkezve az eszközön."""

    def __init__(self, ip: str, user_id: UUID, push_token: str, device_type: str, device_name: str,
                 device_id: UUID | None = None) -> None:
        EnsureExpoToken(ip, user_id, push_token)
        self.ip = ip
        self.user_id = user_id
        self.push_token = push_token
        self.device_type = device_type
        self.device_name = device_name
        self.device_id = device_id

    def __call__(self) -> dict[str, str | int]:
        with SessionLocal() as Session:
            db_token = Session.query(push_tokens_model.PushTokens).filter(
                push_tokens_model.PushTokens.token == self.push_token).first()
            if db_token is None:
                db_token = push_tokens_model.PushTokens(token=self.push_token)
                Session.add(db_token)
            # az app minden indításkor regisztrál: csak a tényleges változás kerül a naplóba
            changed = db_token.user_id != self.user_id or not db_token.is_active
            db_token.user_id = self.user_id
            db_token.device_type = self.device_type
            db_token.device_name = self.device_name
            db_token.device_id = self.device_id
            db_token.is_active = True
            db_token.update_at = datetime.datetime.now(config.Timezone_OBJ)
            try:
                if changed:
                    audit.record(Session, AuditAction.ACCOUNT_DEVICE_REGISTERED,
                                 actor=self.user_id, target=self.user_id)
                Session.commit()
            except IntegrityError as exc:  # ugyanazt a tokent egyszerre két kérés regisztrálta
                raise DatabaseRecordError(
                    ip=self.ip, message="A push token regisztrációja ütközött.",
                    extra={"error_type": type(exc).__name__, "user_id": str(self.user_id), "error_message": str(exc)})
        logger.info(self.ip, {"user_id": str(self.user_id)}, "Push token regisztrálva.")
        return {"message": "Sikeres push token regisztráció.", "status_code": 200}
