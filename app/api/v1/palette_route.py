from uuid import UUID

from fastapi import APIRouter, Depends, Request

from core import  ValidationError, logger
from schemas.IN import PaletteListCommands
from services.auth.token.access import AccessTokenCheck, AccessTokenUserID
from services.group.utils.get import GroupID
from services.palette.service import list_commands_for_member
from utils import GetIP
from utils.rate_limiter import rate_limit

app = APIRouter(
    prefix="/v1/palette",
    tags=["Palette"],
    dependencies=[Depends(rate_limit(200, 5))],
)


class Palette_API:
    """A rich text szerkesztő `/` parancs-rendszerének katalógusa: fix,
    kézzel összeállított parancslista (`task`/`event`/`post`/`minutes`/`file`),
    a felhasználó csoportbeli jogosultságaira szűrve - lásd
    `services/palette/catalog.py`. Az MCP-eszköztártól független: a parancsok
    nem hívnak meg semmit, csak leírják, mit tehet a felhasználó a szövegben
    (a tényleges műveletet a szokásos REST végpontok végzik és engedélyezik)."""

    def __init__(self) -> None:
        self._register_routes()


    @staticmethod
    def _to_group_uuid(ip: str, raw_value: str) -> UUID:
        cleaned = raw_value.strip()
        if cleaned:
            # Ugyanaz a sorrend, mint `RequiredGroupPermissions`-ben: opaque id,
            # majd sima UUID.
            try:
                return GroupID().decode(cleaned)
            except Exception as e:
                logger.debug(ip, {"error_type": type(e).__name__}, "A group_id nem opaque azonosító, UUID-ként próbáljuk.")
                try:
                    return UUID(cleaned)
                except ValueError as e2:
                    logger.debug(ip, {"error_type": type(e2).__name__}, "A group_id nem érvényes UUID.")
        raise ValidationError(ip=ip, message="A group_id mező nem érvényes csoport azonosító.", extra={})

    def _register_routes(self) -> None:
        @app.post("/list-commands", dependencies=[Depends(rate_limit(60, 5))])
        def listcommands(user: PaletteListCommands, request: Request):  # pyright: ignore[reportUnusedFunction]
            ip = GetIP(request)
            AccessTokenCheck(ip=ip, access_token=user.Bearer)()
            user_id = AccessTokenUserID(ip=ip, access_token=user.Bearer)
            group_id = self._to_group_uuid(ip=ip, raw_value=user.group_id)
            return {"commands": list_commands_for_member(ip=ip, group_id=group_id, user_id=user_id)}


Palette_API()
