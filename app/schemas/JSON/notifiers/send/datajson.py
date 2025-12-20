from pydantic import BaseModel
class DataJson(BaseModel):
        title:str
        body:str
        data:str
        sound:str
        priority:str
