import json
from core import config
from typing import Dict, Any, List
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
        self.__jsontodict__()
        self.datajson = DataJson(**self.json)

    def __call__(self):
        pass

    def __jsontodict__(self):
        with open(f"{self.root}/{self.filename}", "r",encoding="utf-8") as file:
            self.json = json.load(file)



    def __createmessage__(self):
        self.message:Dict[str,Any]= {
        "to": self.user_token,
        "title": self.datajson.title,
        "body": self.datajson.body,
        "data": self.datajson.data or {},
        "sound": self.datajson.sound,
        "priority": self.datajson.priority, 
        }
