from services.files.main import MinIOClient
from fastapi import APIRouter,Depends, Request, HTTPException
from fastapi_limiter.depends import RateLimiter
from services.permissions import RequiredGroupPermissions, RequiredPermissions

app = APIRouter(prefix="/v1/files/",tags=["Files"])
class File_Route():
    def __init__(self) -> None:
        self.FILESMANGER = MinIOClient()
        self._register_route()

    def _register_route(self):
        @app.post("upload/start")
        def uploadfile(file):
            raise HTTPException(status_code=501, detail="File upload endpoint is not enabled.")  # SECURITY FIX: VULN-009
