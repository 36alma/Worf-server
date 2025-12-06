import os
from datetime import datetime
from typing import Any
class Logger:

    def error(self,ip:str|bool,e:Any) -> None:
        log:str = "/var/log/worf/error.log"
        if type(ip) is bool:
                ip = "-"
        if not os.path.exists(log):
            with open(file=log,mode="w",encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] [{ip}] {e}\n")
        elif os.path.exists(log):
            with open(file=log,mode="a",encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] [{ip}] {e}\n")

    def warning(self,ip:str|bool,e:Any) -> None:
        log:str = "/var/log/worf/warning.log"
        if type(ip) is bool:
                ip = "-"
        if not os.path.exists(log):
            with open(file=log,mode="w",encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] [{ip}] {e}\n")
        elif os.path.exists(log):
            with open(file=log,mode="a",encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] [{ip}] {e}\n")

    def info(self,ip:str|bool,e:Any) -> None:
        log:str = "/var/log/worf/info.log"
        if type(ip) is bool:
                ip = "-"
        if not os.path.exists(log):
            with open(file=log,mode="w",encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] [{ip}] {e}\n")
        elif os.path.exists(log):
            with open(file=log,mode="a",encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] [{ip}] {e}\n")
    
    def debug(self,ip:str|bool,e:Any) -> None:
        if os.getenv("APP_DEBUG","False").lower() == "true":
            log:str = "/var/log/worf/debug.log"
            if type(ip) is bool:
                ip = "-"
            if not os.path.exists(log):
                with open(file=log,mode="w",encoding="utf-8") as f:
                    f.write(f"[{datetime.now()}] [{ip}] {e}\n")
            elif os.path.exists(log):
                with open(file=log,mode="a",encoding="utf-8") as f:
                    f.write(f"[{datetime.now()}] [{ip}] {e}\n")
    
    def auth(self,ip:str|bool,types:str,e:Any) -> None:
        log:str = "/var/log/worf/auth.log"
        if type(ip) is bool:
                ip = "-"
        if not os.path.exists(log):
            with open(file=log,mode="w",encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] [{ip}] [{types}] {e}\n")
        elif os.path.exists(log):
            with open(file=log,mode="a",encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] [{ip}] [{types}] {e}\n")

    def access(self,ip:str|bool,e:Any) -> None:
        log:str = "/var/log/worf/access.log"
        if type(ip) is bool:
                ip = "-"
        if not os.path.exists(log):
            with open(file=log,mode="w",encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] [{ip}] {e}\n")
        elif os.path.exists(log):
            with open(file=log,mode="a",encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] [{ip}] {e}\n")
    
    def mail(self,ip:str|bool,e:Any) -> None:
        log:str = "/var/log/worf/mail.log"
        if type(ip) is bool:
                ip = "-"
        if not os.path.exists(log):
            with open(file=log,mode="w",encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] [{ip}] {e}\n")
        elif os.path.exists(log):
            with open(file=log,mode="a",encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] [{ip}] {e}\n")

    def Log(self,ip:str|bool,e:Any) -> None:
        log:str = "/var/log/worf/log.log"
        if type(ip) is bool:
                ip = "-"
        if not os.path.exists(log):
            with open(file=log,mode="w",encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] [{ip}] {e}\n")
        elif os.path.exists(log):
            with open(file=log,mode="a",encoding="utf-8") as f:
                f.write(f"[{datetime.now()}] [{ip}] {e}\n")

logger = Logger()
