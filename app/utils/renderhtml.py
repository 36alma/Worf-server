from core import config, FileAccessError
from typing import Any, Optional
from pydantic import BaseModel
from pathlib import Path
from fastapi.templating import Jinja2Templates
from fastapi import Request


class RenderHTML():
    def __init__(self, request: Request, ip: str, folder: str, filename: str,
                 query: Optional[BaseModel] = None) -> None:
        self.request = request
        self.ip = ip
        self.context: dict[str, Any] = {
            "request": request,
            "DOMAIN": config.DOMAIN,
            "SUPPORT_MAIL": config.SUPPORT_MAIL,
            "APP_NAME": config.APP_NAME,
            "OPEN_REGISTER": config.OPEN_REGISTER
        }
        self.folder = folder
        self.filename = filename
        self.query = query
        if query is not None:
            self.data = vars(query).copy()

    def __call__(self) -> Any:
        if self.__checkfileisexits():
            templates = Jinja2Templates(directory=self.folder)
            if self.query is not None:
                self.__adddataitemstocontext()
            return templates.TemplateResponse(self.request, self.filename, self.context)
        else:
            raise FileAccessError(
                ip=self.ip, message=f"A fájl nem található amikor a HTML renderelés történik! ({self.folder}/{self.filename})")

    def __checkfileisexits(self):
        file_path = Path.cwd() / self.folder / self.filename
        return file_path.is_file()

    def __adddataitemstocontext(self):
        for key, value in self.data.items():
            self.context[key] = value
