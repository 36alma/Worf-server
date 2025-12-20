from schemas.IN import UserLogin
from db.session import SessionLocal
from models import user_model,devices_model
import uuid6
import hashlib
import datetime
from core import config,logger,RecordNotFoundError
from services.auth.untils import DeviceCheck
from typing import Optional
class LoginHandel():
    def __init__(self,ip:str,device_type:str,safe_device:bool,user_id:str,device_token:Optional[str]= None) -> None:
        self.device_type = device_type
        self.safe_device = safe_device
        self.ip = ip    
        self.user_id = user_id
        self.device_token = device_token

    
    def __call__(self,ip:str,user:UserLogin):
        if self.__device_is_exists() == True:
            logger.auth(ip=self.ip,types="DeviceUpdate",e=f"(USER_ID:{self.user_id}) Eszköz frissítve.")
            self.__device_update()
        else:
            logger.auth(ip=self.ip,types="DeviceSave",e=f"(USER_ID:{self.user_id}) Eszköz létrehozva.")
            self.__device_save()

        # TODO CRETATE ACCESS TOKEN AND REFRESH TOKEN

    def __device_is_exists(self) -> bool:
        if self.device_token:
            self.device_check = DeviceCheck(ip=self.ip,device_token=self.device_token,user_id=self.user_id)
            if self.device_check() == True:
                return True
            else:
                return False
        else:
            return False
    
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