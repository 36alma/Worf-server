from models import user_model
from core import passwordmanger, UserNotFoundError, AuthenticationError, UserIsInactive
from db.session import SessionLocal
from uuid import UUID


class PasswordCheck:
    """Jelszóellenőrző segédosztály.

    Használat:
        >>> is_valid = PasswordCheck(ip="1.2.3.4", id="123", password="Titkos123!")
        >>> if is_valid:
        ...     print("Jó jelszó")

    Visszatérés:
        bool - True, ha a megadott jelszó megegyezik az adatbázisban tárolttal, ellenkező esetben False.

    Kivétel:
        UserIsInactive - ha a felhasználó `is_active` mezője False.
        UserNotFoundError - ha a kért `id` nem található az adatbázisban.
        AuthenticationError - bármely egyéb, nem várt hiba a jelszóellenőrzés közben.
    """

    def __new__(cls, ip: str, id: UUID, password: str):  # type: ignore[misc]
        with SessionLocal() as session:
            db_hash = session.query(user_model.User).filter(user_model.User.id == id).first()
        if db_hash:
            if db_hash.is_active:
                return passwordmanger.Check(db_passsword=db_hash.password, user_password=password)
            else:
                raise UserIsInactive(
                    ip=ip, message="A felhasználó inaktív a jelszó ellenőrzése során.", extra={})
        elif not db_hash:
            raise UserNotFoundError(
                ip=ip, message="A felhasználó nem található a jelszó ellenőrzése során.", extra={"user_id": str(id)})
        else:
            raise AuthenticationError(
                ip=ip, message="Ismeretlen hiba történt a jelszó ellenőrzése során.", extra={"user_id": str(id)})
