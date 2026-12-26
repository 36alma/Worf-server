import datetime
from typing import Literal, Optional

from pydantic import Field, field_validator

from schemas.IN.bearer import Bearer

SearchKind = Literal["task", "post", "minutes", "file", "group"]


def _as_utc(value: Optional[datetime.datetime]) -> Optional[datetime.datetime]:
    """Az időzóna nélkül küldött időpont UTC-nek számít."""
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=datetime.timezone.utc)
    return value


class SearchQuery(Bearer):
    """Szabad szöveges keresés a hívó által látható tartalomban. A `query`-n kívül minden mező elhagyható."""
    query: str = Field(
        min_length=1, max_length=200, examples=["admin jogosultság"],
        description="A keresett szöveg. Kis- és nagybetű, ékezet és írásjel nem számít; minden szónak szerepelnie "
                    "kell, a szó eleje is elég. Legalább egy kétbetűs szó kell, különben a válasz üres.")
    types: Optional[list[SearchKind]] = Field(
        default=None, min_length=1, max_length=5,
        description="Csak ezek a típusok. Alapból mind. A kommentek a `task`, a napirendi pontok a `minutes` részei.")
    group_ids: Optional[list[str]] = Field(
        default=None, min_length=1, max_length=50,
        description="Csak ezek a csoportok (titkosított csoportazonosítók). Ami a hívónak nem elérhető, az "
                    "csendben kimarad.")
    date_from: Optional[datetime.datetime] = Field(
        default=None, description="Csak az ekkor vagy később módosított elemek (`updated_at`). Időzóna nélkül UTC.")
    date_to: Optional[datetime.datetime] = Field(
        default=None, description="Csak az ekkor vagy korábban módosított elemek. A puszta dátum éjfélt jelent.")
    mine: bool = Field(
        default=False,
        description="Csak a sajátok: hozzám rendelt vagy általam felvett feladat, saját komment, saját poszt, általam "
                    "vezetett jegyzőkönyv, saját fájl.")
    include_archived: bool = Field(
        default=False,
        description="Az archivált feladatok és jegyzőkönyvek, a leváltott jegyzőkönyv-verziók és a saját archivált "
                    "posztok is. A kuka tartalma sosem jelenik meg.")
    limit: int = Field(default=20, ge=1, le=50, description="Találatok száma egy oldalon.")
    offset: int = Field(default=0, ge=0, le=1000, description="Ennyi találatot ugorjon át (lapozás).")

    _dates_in_utc = field_validator("date_from", "date_to")(_as_utc)


class SearchSimilar(Bearer):
    """Egy meglévő elemhez hasonló című elemek (pl. egy fájl menüjéből: "hasonló fájlok keresése")."""
    type: SearchKind = Field(description="A kiinduló elem típusa.")
    id: str = Field(
        min_length=1, max_length=200,
        description="A kiinduló elem titkosított azonosítója, ahogy bármelyik végponttól érkezett.")
    types: Optional[list[SearchKind]] = Field(
        default=None, min_length=1, max_length=5,
        description="Milyen típusú elemek között keressen. Alapból a kiinduló elem típusában.")
    limit: int = Field(default=10, ge=1, le=50, description="Legfeljebb ennyi találat.")
