import hashlib
from db.session import SessionLocal
from models import devices_model
from core import AuthenticationError, logger
from uuid import UUID


class DeviceCheck():
    """
    Eszköz ellenőrzése
    Args:
        ip: str
        device_token: str
        user_id: UUID
    Returns:
        bool
    Raises:
        AuthenticationError: Ha a megadott eszköz token nem található.
    Example:
        device_check = DeviceCheck(ip="127.0.0.1",device_token="1234567890",user_id="1234567890")
        if device_check() == True:
            print("Eszköz ellenőrzése sikeres.")
        else:
            print("Eszköz ellenőrzése sikertelen.")
    """

    def __init__(self, ip: str, device_token: str, user_id: UUID) -> None:
        self.ip = ip
        self.raw_token = device_token
        self.user_id = user_id

    def __call__(self) -> bool:
        self.__hashcorvert()
        if self.__tokens_matched() == True:
            logger.auth(
                ip=self.ip, types="DeviceCheck", e=f"(DEVICE_TOKEN:{
                    self.raw_token}) A megadott eszköz token található.")
            return True
        else:
            return False

    def __hashcorvert(self):
        self.user_token_hash = hashlib.sha256(self.raw_token.encode()).hexdigest()

    def __tokens_matched(self) -> bool:
        with SessionLocal() as Session:
            db_hash = Session.query(
                devices_model.Devices).filter(
                devices_model.Devices.name == self.user_token_hash,
                devices_model.Devices.user_id == self.user_id).first()
        if db_hash:
            return True
        else:
            raise AuthenticationError(
                ip=self.ip, message=f"(DEVICE_TOKEN:{
                    self.raw_token}) A megadott eszköz token nem található.")
