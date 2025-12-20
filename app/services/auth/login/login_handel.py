from schemas.IN import UserLogin
from db.session import SessionLocal
from models import user_model,devices_model
import uuid6
import hashlib
import datetime
from core import config,logger
class LoginHandel():
    def __init__(self,ip:str,device_type:str,safe_device:bool,user_id:str) -> None:
        self.device_type = device_type
        self.safe_device = safe_device
        self.ip = ip    
        self.user_id = user_id
    def __call__(self,ip:str,user:UserLogin):
        pass

    def __device_save(self):
        self.raw_name = str(uuid6.uuid7())
        name = hashlib.sha256(self.raw_name.encode('utf-8')).hexdigest()
        with SessionLocal() as Session:
            device = devices_model.Devices(name=name,type=self.device_type,safe_device=self.safe_device,ip=self.ip,last_authentication=datetime.datetime.now(config.Timezone_OBJ).timestamp(),user_id=self.user_id)
            Session.add(device)
            Session.commit()
            logger.auth(ip=self.ip,types="DeviceSave",e=f"(USER_ID:{self.user_id}) Eszköz létrehozva.")

    def __device_update(self):
        with SessionLocal() as Session:
            device = Session.query(devices_model.Devices).filter(devices_model.Devices.name == self.device_token).first()
            if device:
                device.last_authentication = datetime.datetime.now(config.Timezone_OBJ).timestamp()
                Session.commit()
            else:
                raise RecordNotFoundError(message=f"(DEVICE_TOKEN:{self.device_token}) A megadott eszköz token nem található.",ip=self.ip)