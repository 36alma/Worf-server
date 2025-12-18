from schemas.IN import UserLogin
from db.session import SessionLocal
from models import user_model

class LoginHandel():
    def __new__(cls,ip:str,user:UserLogin):
        pass

    def __device_save(self):
        self.raw_name = str(uuid6.uuid7())
        name = hashlib.sha256(self.raw_name.encode('utf-8')).hexdigest()
        with SessionLocal() as Session:
            device = devices_model.Devices(name=name,type=self.device_type,safe_device=self.safe_device,ip=self.ip,last_authentication=datetime.datetime.now(config.Timezone_OBJ).timestamp(),user_id=self.user_id)
            Session.add(device)
            Session.commit()
            logger.auth(ip=self.ip,types="DeviceSave",e=f"(USER_ID:{self.user_id}) Eszköz létrehozva.")
    