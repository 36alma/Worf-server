from typing import Any
from uuid import UUID

from fastapi import APIRouter, Request

from core import AuthenticationError
from schemas.IN import SearchQuery, SearchSimilar
from schemas.OUT.search import SearchResponse
from services.search import CallerFromToken, DecodeID, FindSimilar, SearchAll, SearchCaller, SearchFilters
from services.search.access import GROUP, KINDS
from utils import GetIP
from utils.rate_limiter import UserRateLimit

app = APIRouter(prefix="/v1/search", tags=["Search"])


class Search_API:
    """Csoportokon átívelő keresés. Nincs `group_id` és jogosultság-dekorátor: a kereső minden típust a saját
    láthatósági szabályával szűr a lekérdezésben, a nem elérhető tartalom csendben kimarad (nincs 403)."""

    def __init__(self) -> None:
        # Gépelés közben hívják, ezért felhasználónként külön keret kell; a két végpont közös keretet fogyaszt.
        self._limit = UserRateLimit("search", times=120, minutes=1)
        self._register_routes()

    def _caller(self, request: Request, bearer: str) -> tuple[str, SearchCaller]:
        ip = GetIP(request)
        if not ip.strip():
            raise AuthenticationError(ip=False, message="IP nem található", extra={})
        caller = CallerFromToken(ip=ip, access_token=bearer)
        self._limit.check(ip=ip, key=str(caller.user_id))
        return ip, caller

    @staticmethod
    def _group_ids(ip: str, values: list[str] | None) -> frozenset[UUID] | None:
        return None if values is None else frozenset(DecodeID(ip, GROUP, value) for value in values)

    def _register_routes(self) -> None:
        @app.post("", response_model=SearchResponse, summary="Keresés a rendszerben")
        def search(user: SearchQuery, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
            """Feladatok (kommentekkel), posztok, jegyzőkönyvek (napirendi pontokkal), fájlnevek és csoportok között
            keres, a hívó összes csoportjában. Ha egy szó illik egy csoport nevére, a többi szót abban a csoportban
            is keresi, és előre sorolja: az `admin szerver` az Admin csoport „szerver” elemeit hozza elöl.

            Csak olyan találat jön vissza, amelyet a hívó meg is nyithat; a darabszámok sem árulnak el mást."""
            ip, caller = self._caller(request, user.Bearer)
            filters = SearchFilters(
                kinds=frozenset(user.types or KINDS), group_ids=self._group_ids(ip, user.group_ids),
                date_from=user.date_from, date_to=user.date_to, mine=user.mine, include_archived=user.include_archived)
            return SearchAll(
                ip=ip, caller=caller, query=user.query, filters=filters, limit=user.limit, offset=user.offset)

        @app.post("/similar", response_model=SearchResponse, summary="Hasonló elemek keresése")
        def similar(user: SearchSimilar, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
            """Egy meglévő elemhez hasonló CÍMŰ elemek, a legjobban hasonlítóval elöl; a kiinduló elem nincs köztük.
            Fájlnál a kiterjesztés nem számít, az azonos mappa és típus kis előnyt ad. A `types` megadásával más
            típusban is kereshet: egy fájlhoz így a kapcsolódó feladatok is megtalálhatók.

            Ha a kiinduló elem nem létezik, vagy a hívó nem láthatja, a válasz egyformán 404."""
            ip, caller = self._caller(request, user.Bearer)
            return FindSimilar(
                ip=ip, caller=caller, kind=user.type, item_id=DecodeID(ip, user.type, user.id), kinds=user.types,
                limit=user.limit)


Search_API()
