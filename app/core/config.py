import dotenv
import os
from pathlib import Path
from core import UnsafeOperationError

class Config:
    def __init__(self) -> None:
        self.BASE_DIR = Path(__file__).resolve().parent.parent.parent
        self.ENV_PATH = self.BASE_DIR / '.env'
        dotenv.load_dotenv(dotenv_path=self.ENV_PATH)
        self.APP_PORT:int = int(os.getenv(key="APP_PORT",default=6060))
        self.APP_DEBUG:bool = bool(os.getenv(key="APP_DEBUG",default="False").lower())
        self.WORF_AUTH:bool = bool(os.getenv(key="WORF_AUTH",default="True").lower())
        self.DB_HOST= os.getenv(key="DB_HOST",default="db")
        self.DB_PORT= os.getenv(key="DB_PORT",default=3306)
        self.DB_USER= os.getenv(key="DB_USER",default="worf-user")
        self.DB_PASS= os.getenv(key="DB_PASS",default="secretpass")
        self.DB_NAME= os.getenv(key="DB_NAME",default="worf")
        if self.DB_PASS == "secretpass":
            raise UnsafeOperationError("Az adatbázis jelszó alapértelmezett értéken van. Kérlek, módosítsd a biztonság érdekében.")
        if self.APP_DEBUG not in [True,False]:
            raise UnsafeOperationError("Az APP_DEBUG környezeti változó érvénytelen értéken van. Használd a 'True' vagy 'False' értékeket.")
        

config = Config()