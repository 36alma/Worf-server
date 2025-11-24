import os
from datetime import datetime
from typing import Any
class Logger:

    def error(self,e:Any) -> None:
        log:str = "/var/log/worf/error.log"
        if not os.path.exists(log):
            with open(file=log,mode="w",encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] {e}\n")
        elif os.path.exists(log):
            with open(file=log,mode="a",encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] {e}\n")

    def warning(self,e:Any) -> None:
        log:str = "/var/log/worf/warning.log"
        if not os.path.exists(log):
            with open(file=log,mode="w",encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] {e}\n")
        elif os.path.exists(log):
            with open(file=log,mode="a",encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] {e}\n")

    def info(self,e:Any) -> None:
        log:str = "/var/log/worf/info.log"
        if not os.path.exists(log):
            with open(file=log,mode="w",encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] {e}\n")
        elif os.path.exists(log):
            with open(file=log,mode="a",encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] {e}\n")
    
    def debug(self,e:Any) -> None:
        if os.getenv("APP_DEBUG","False").lower() == "true":
            log:str = "/var/log/worf/debug.log"
            if not os.path.exists(log):
                with open(file=log,mode="w",encoding="utf-8") as f:
                    f.write(f"[{datetime.now()}] {e}\n")
            elif os.path.exists(log):
                with open(file=log,mode="a",encoding="utf-8") as f:
                    f.write(f"[{datetime.now()}] {e}\n")
    
    def auth(self,types:str,e:Any) -> None:
        log:str = "/var/log/worf/auth.log"
        if not os.path.exists(log):
            with open(file=log,mode="w",encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] {e}\n")
        elif os.path.exists(log):
            with open(file=log,mode="a",encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] [{types}] {e}\n")

    def access(self,e:Any) -> None:
        log:str = "/var/log/worf/access.log"
        if not os.path.exists(log):
            with open(file=log,mode="w",encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] {e}\n")
        elif os.path.exists(log):
            with open(file=log,mode="a",encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] {e}\n")
    
    def mail(self,e:Any) -> None:
        log:str = "/var/log/worf/mail.log"
        if not os.path.exists(log):
            with open(file=log,mode="w",encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] {e}\n")
        elif os.path.exists(log):
            with open(file=log,mode="a",encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] {e}\n")

logger = Logger()
