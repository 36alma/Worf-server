"""A kereső válasza. Minden szöveg (cím, részlet) SIMA SZÖVEG, nem HTML: szövegként kell megjeleníteni."""
from typing import Annotated, Literal, Optional, Union

from pydantic import BaseModel, Field


class SearchHighlights(BaseModel):
    title: list[list[int]] = Field(
        description="A címben kiemelendő részek `[kezdet, vég)` párokként, JavaScript-indexeléssel: "
                    "`title.slice(kezdet, vég)`.", examples=[[[0, 5]]])
    snippet: list[list[int]] = Field(description="Ugyanez a szövegrészletben.", examples=[[[12, 17]]])


class SearchGroup(BaseModel):
    id: str = Field(description="Titkosított csoportazonosító.")
    name: str


class SearchFolder(BaseModel):
    id: str = Field(description="Titkosított mappaazonosító.")
    name: str


class TaskExtra(BaseModel):
    issue_key: str
    status: str
    priority: str
    task_type: str
    due_at: Optional[str]
    is_archived: bool


class PostExtra(BaseModel):
    status: str
    is_global: bool


class MinutesExtra(BaseModel):
    status: str
    meeting_date: str
    is_archived: bool


class FileExtra(BaseModel):
    mime_type: Optional[str]
    size_bytes: Optional[int]
    scope: str = Field(description="`private` vagy `group`.")
    is_owner: bool
    has_thumbnail: bool = Field(description="Kérhető-e bélyegkép (`GET /v1/files/{id}/thumbnail`).")
    folder: Optional[SearchFolder] = Field(description="A tartalmazó mappa, ha a hívó azt is láthatja.")


class GroupExtra(BaseModel):
    pass


class _SearchHit(BaseModel):
    id: str = Field(description="Titkosított azonosító: ezt kell visszaküldeni az elem saját végpontjának. Minden "
                                "válaszban más, ezért összehasonlításra és listakulcsnak nem alkalmas.")
    key: str = Field(description="Állandó kulcs ugyanahhoz az elemhez (pl. React `key`). Azonosítóként nem használható.")
    title: str
    snippet: Optional[str] = Field(description="Rövid részlet az egyezés környékéről, vagy `null`, ha nincs szöveg.")
    highlights: SearchHighlights
    matched_in: Literal["title", "content", "comment", "agenda"] = Field(
        description="Hol volt a legerősebb egyezés: cím, tartalom, komment vagy napirendi pont.")
    group: Optional[SearchGroup] = Field(description="Az elem csoportja, ha van, és a hívó tagja.")
    score: float = Field(description="Relevancia 0 és 1 között; a lista eszerint rendezett.")
    updated_at: str = Field(description="Utolsó módosítás (fájlnál feltöltés, csoportnál létrehozás), ISO 8601 UTC.")


class TaskHit(_SearchHit):
    type: Literal["task"]
    extra: TaskExtra


class PostHit(_SearchHit):
    type: Literal["post"]
    extra: PostExtra


class MinutesHit(_SearchHit):
    type: Literal["minutes"]
    extra: MinutesExtra


class FileHit(_SearchHit):
    type: Literal["file"]
    extra: FileExtra


class GroupHit(_SearchHit):
    type: Literal["group"]
    extra: GroupExtra


SearchHit = Annotated[Union[TaskHit, PostHit, MinutesHit, FileHit, GroupHit], Field(discriminator="type")]


class SearchCounts(BaseModel):
    task: int = 0
    post: int = 0
    minutes: int = 0
    file: int = 0
    group: int = 0


class SearchResponse(BaseModel):
    total: int = Field(description="Az összes találat száma, nem csak az aktuális oldalé.")
    counts: SearchCounts = Field(description="Az összes találat típusonként.")
    fuzzy: bool = Field(description="Igaz, ha alig volt pontos egyezés, ezért a lista végén hasonlóan írt címek is állnak.")
    limit: int
    offset: int
    results: list[SearchHit]
