from services.notifiers.structures import __all__
from db.session import SessionLocal
class Notifiers():
    def __init__(self)->None:
        self.notification_platform = [
            "telegram",
            "email",
            "all"
        ]
        self.notification_type:list[str] = []
        for i in __all__:
            self.notification_type.append(str(i))

    def send(self,notification_type:str,notification_platform:str,user_id:str):
        if notification_type in self.notification_type:
            if notification_platform in self.notification_platform:
                pass
            elif notification_platform not in self.notification_platform:
                pass
            else:
                pass
        elif notification_type not in self.notification_type:
            pass
        else:
            pass


