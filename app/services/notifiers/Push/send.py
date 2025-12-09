import json
import requests
from db.session import SessionLocal
from core import config,logger,PushSendError
from typing import Dict, Any, List
from models import push_tokens_model, notification_preferences_model
import uuid6
class DataJson():
    def __init__(self,title:str,body:str,data:str,sound:str,priority:str) -> None:
        self.title = title
        self.body = body 
        self.data = data
        self.sound = sound
        self.priority = priority

class PushSend():
    def __init__(self,user_id:List[str],root:str,filename:str):
        self.user_id = user_id
        self.root = root
        self.filename = filename
        self.push_id = uuid6.uuid7()
        self.__jsontodict__()
        self.datajson = DataJson(**self.json)
        self.__getuserspushtoken__()
        self.__createmessage__()

    def __call__(self):
        return self.__send__()

    def __jsontodict__(self):
        with open(f"{self.root}/{self.filename}", "r",encoding="utf-8") as file:
            self.json = json.load(file)

    def __getuserspushtoken__(self):
        users_token:List[str] = []
        tokens_to_log: List[tuple[str, str]] = []
        for user_id in self.user_id:
            with SessionLocal() as Session:
                user_token = Session.query(push_tokens_model.PushTokens).filter(push_tokens_model.PushTokens.user_id == user_id)
                if user_token:
                    for i in user_token:
                        if i.is_active == True:
                            users_token.append(i.token)
                            tokens_to_log.append((user_id, i.token))
                        else:
                            logger.debug(True, f"Inactive push token skipped for user {user_id}: {i.token}")
        if tokens_to_log:
            with SessionLocal() as session:
                for user_id, token in tokens_to_log:
                    session.add(
                        notification_preferences_model.NotificationLogs(
                            user_id=user_id,
                            push_id=self.push_id
                            token=token,
                            title=self.datajson.title,
                            body=self.datajson.body,
                            data=self.datajson.data,
                            status=notification_preferences_model.Status_Type.Send,
                        )
                    )
                session.commit()
            logger.Log(True,f"Push notification logged for users: {', '.join(sorted({uid for uid, _ in tokens_to_log}))}")
        else:
            logger.warning(True, f"No active push tokens found for users: {', '.join(self.user_id)}")
        self.users_token = users_token

    def __createmessage__(self):
        self.message:Dict[str,Any]= {
        "to": self.users_token,
        "title": self.datajson.title,
        "body": self.datajson.body,
        "data": self.datajson.data or {},
        "sound": self.datajson.sound,
        "priority": self.datajson.priority, 
        }

    def __send__(self):
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        if config.EXPO_ACCESS_TOKEN:
            headers["Authorization"] = f"Bearer {config.EXPO_ACCESS_TOKEN}"
        try:
            r = requests.post(config.EXPO_PUSH_URL,json=self.message,headers=headers,timeout=15)
            r.raise_for_status()
            payload = r.json()
        except requests.RequestException as e:
            raise PushSendError(f"(PUSH_ID:{self.push_id}) {e}")
        return payload