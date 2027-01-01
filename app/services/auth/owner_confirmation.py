"""Admin jelszócsere vagy 2FA-kikapcsolás után a fiók zárolt, amíg a tulajdonos e-mailen át nem igazolja magát.

A megerősítés a jelszó-visszaállítás: a levélben kapott linken beállított új jelszó oldja fel,
így az admin által ismert jelszó sem marad érvényben.
"""
import datetime

from schemas.IN import UserForgetPassword
from services.auth.forget_password.forget_password import Auth_Forget_Password

OWNER_CONFIRMATION_MESSAGE = (
    "A fiókodat egy rendszergazda módosította. Küldtünk egy levelet: "
    "a benne lévő linken állíts be új jelszót, utána tudsz belépni."
)


def needs_owner_confirmation(db_user: object) -> bool:
    return isinstance(getattr(db_user, "owner_confirmation_required_at", None), datetime.datetime)


def send_owner_confirmation(ip: str, email: str) -> None:
    Auth_Forget_Password(ip=ip, user=UserForgetPassword.model_construct(email=email))()
