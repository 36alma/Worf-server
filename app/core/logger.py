import os
from datetime import datetime
from typing import Any
class Logger:

    def error(self,e:Any) -> None:
        log:str = "/var/logs/worf/error.log"
        if not os.path.exists(log):
            with open(file=log,mode="w",encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] {e}")
        elif os.path.exists(log):
            with open(file=log,mode="w",encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] {e}")

    def warning(self,e:Any) -> None:
        log:str = "/var/logs/worf/warning.log"
        if not os.path.exists(log):
            with open(file=log,mode="w",encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] {e}")
        elif os.path.exists(log):
            with open(file=log,mode="w",encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] {e}")

    def info(self,e:Any) -> None:
        log:str = "/var/logs/worf/info.log"
        if not os.path.exists(log):
            with open(file=log,mode="w",encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] {e}")
        elif os.path.exists(log):
            with open(file=log,mode="w",encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] {e}")
    
    def debug(self,e:Any) -> None:
        if os.getenv("APP_DEBUG","False").lower() == "true":
            log:str = "/var/logs/worf/debug.log"
            if not os.path.exists(log):
                with open(file=log,mode="w",encoding="utf-8") as f:
                    f.write(f"[{datetime.now()}] {e}")
            elif os.path.exists(log):
                with open(file=log,mode="w",encoding="utf-8") as f:
                    f.write(f"[{datetime.now()}] {e}")
    
    def auth(self,e:Any) -> None:
        log:str = "/var/logs/worf/auth.log"
        if not os.path.exists(log):
            with open(file=log,mode="w",encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] {e}")
        elif os.path.exists(log):
            with open(file=log,mode="w",encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] {e}")

    def access(self,e:Any) -> None:
        log:str = "/var/logs/worf/access.log"
        if not os.path.exists(log):
            with open(file=log,mode="w",encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] {e}")
        elif os.path.exists(log):
            with open(file=log,mode="w",encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] {e}")
    
    def mail(self,e:Any) -> None:
        log:str = "/var/logs/worf/mail.log"
        if not os.path.exists(log):
            with open(file=log,mode="w",encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] {e}")
        elif os.path.exists(log):
            with open(file=log,mode="w",encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] {e}")

logger = Logger()
