from fastapi import APIRouter, Request
app = APIRouter(
    prefix="/v1/settings/",
    tags=["Settings"]
)

class Settings_Api():
    def __init__(self) -> None:
        self.__registerroute()

    def __registerroute(self):
        app.post('/username_change')
        def username_change():
            pass
        app.post('/email_change')
        def email_change():
            pass
        app.post('/push_status_change')
        def push_status_change():
            pass