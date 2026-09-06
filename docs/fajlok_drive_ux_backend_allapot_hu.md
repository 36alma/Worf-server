# Files – Drive-UX backend funkciók: aktuális állapot

Ez a dokumentum a frontend csapat eredeti `fajlok_hianyzo_funkciok` listáját
veti össze a **jelenlegi (`Sprint` branch) backend kóddal**.

**Frissítés: mind az 5 pont el lett készítve.** Az 1. pont (mappák) már a
korábbi állapotfelmérés idején is készen volt, csak a frontend eredeti
kontraktus-elemzése (`lib/api/files.ts`) még a mappák előtti állapotot
tükrözte. A 2–5. pont (csillagozás, "megosztva velem", tárhely-usage, tömeges
megosztás) ezen munkamenet során lett megvalósítva a lentebb leírt
endpointokkal, DB táblákkal és sémabővítésekkel.

---

## 1) Mappák — ✅ KÉSZ, wire-elve

`app/api/v1/folders_route.py` (prefix: **`/v1/folders`**, nem
`/v1/files/folders`!), regisztrálva `app/main.py`-ban, a `FolderService`
(`app/services/files/folder_service.py`) mögötte teljes CRUD + trash + share
logikával. Ugyanazt a mintát követi, mint a fájl-endpointok: `Bearer` a body-ban,
POST, `rate_limit(20, 5)`, `extra="forbid"` séma.

| Endpoint | Payload (lényeg) | Válasz |
|---|---|---|
| `POST /v1/folders/create` | `name, scope, group_id?, parent_folder_id?` | `FolderCreateResponse` |
| `POST /v1/folders/rename` | `folder_id, name` | `FolderRenameResponse` |
| `POST /v1/folders/move` | `folder_id, new_parent_folder_id?` | `FolderMoveResponse` |
| `POST /v1/folders/metadata` | `folder_id` | `FolderMetadataResponse` (tartalmaz `is_owner`-t) |
| `POST /v1/folders/list` | `folder_id?, scope, group_id?, offset, limit` | `FolderListResponse`: **egyben** adja vissza az almappákat (`subfolders`) és a bennük lévő fájlokat (`files`), külön `subfolder_total`/`file_total` számlálóval |
| `POST /v1/folders/delete` | `folder_id` | soft delete → kuka |
| `GET /v1/folders/trash` | (query/header) | `FolderTrashListResponse` |
| `POST /v1/folders/restore` | `folder_id` | `FolderRestoreResponse` |
| `POST /v1/folders/permanent-delete` | `folder_id` | tényleges törlés (rekurzív, a leszármazott fájlok object store objektumaival együtt) |
| `POST /v1/folders/audit/log` | `folder_id, offset, limit` | `FolderAuditLogResponse` |
| `POST /v1/folders/share/user`, `/share/user/revoke`, `/share/user/list` | mint a fájl user-share végpontok, `can_view/can_download/can_upload/can_edit/can_delete/can_share` flagekkel | — |
| `POST /v1/folders/share/group`, `/share/group/revoke`, `/share/group/list` | ua. csoportra | — |

Fontos részletek a frontend integrációhoz:

- A `folder_id`, akárcsak a `file_id`, **titkosított string** (`FolderID` codec,
  `services/files/utils/get/folders_id.py`) — sosem nyers UUID.
- A meglévő `POST /v1/files/list` payloadja **már most is elfogadja** a
  `folder_id`-t (`schemas/IN/files.py:FileList.folder_id`), és a
  `FileListEntry`/`FileMetadataResponse` már visszaadja a fájl `folder_id`-ját
  (`schemas/OUT/files.py`) — tehát a fájl oldali kontraktus már fel volt
  készítve a mappákra, csak a mappa-navigációhoz saját listázó endpoint
  (`/v1/folders/list`) kellett, ami elkészült.
- Root szinten (`folder_id` nélkül) a `/v1/folders/list` a gyökér almappáit és
  gyökér-fájljait adja vissza.
- A mappa `scope` ugyanaz a `"private"`/`"group"` fogalom, mint a fájloknál.

**Frontend teendő:** a "mappák" placeholder/letiltott állapot feloldható,
mappa-navigáció + breadcrumb + "Új mappa" gomb megvalósítható a fenti
endpointokkal. Az eredeti javaslatban szereplő `/v1/files/folders/*` útvonalak
helyett **`/v1/folders/*`** a tényleges prefix.

---

## 2) Csillagozás / kedvencek — ✅ KÉSZ

Új `file_stars` tábla (`models/files/file_stars.py`,
`FileStarModel`) — per-user csillagozás, egy sor vagy egy fájlra, vagy egy
mappára vonatkozik (`chk_file_star_target` CHECK: pontosan az egyik mező
töltött), egyedi `(user_id, file_id)` / `(user_id, folder_id)` parciális
indexekkel. Migráció: `c4d5e6f7a8b9_add_file_stars_and_star_audit_actions.py`,
ami a `chk_audit_action`-t is bővíti `star`/`unstar` (fájl) és
`folder_star`/`folder_unstar` (mappa) akciókkal. Logika: `StarService`
(`services/files/star_service.py`).

| Endpoint | Payload | Válasz |
|---|---|---|
| `POST /v1/files/star` | `{ Bearer, file_id }` | `StarResponse` |
| `POST /v1/files/unstar` | `{ Bearer, file_id }` | `StarResponse` |
| `POST /v1/folders/star` | `{ Bearer, folder_id }` | `FolderStarResponse` |
| `POST /v1/folders/unstar` | `{ Bearer, folder_id }` | `FolderStarResponse` |
| `POST /v1/files/starred/list` | `{ Bearer, offset, limit }` | `StarredListResponse`: `files` + `folders` egyben, `file_total`/`folder_total` |

A csillagozáshoz legalább VIEW jogkör kell a fájlon/mappán
(`access_control.has_file_capability`/`has_folder_capability`). Az `is_starred`
mező bekerült a `FileListEntry`, `FileMetadataResponse`, `FolderListEntry` és
`FolderMetadataResponse` sémákba is, tehát a sima `/v1/files/list` és
`/v1/folders/list`/`metadata` válaszok is jelzik, ha az adott elem csillagozott
— nem csak a dedikált `starred/list` végponton.

---

## 3) "Megosztva velem" külön nézet — ✅ KÉSZ

`SharedViewService` (`services/files/shared_view_service.py`),
`POST /v1/files/shared-with-me/list` — `{ Bearer, offset, limit }` →
`SharedWithMeListResponse` (`files` + `folders` egyben). Az aggregálás a
bejelentkezett user **összes csoportján** átível, három forrásból: közvetlen
user-share (`files_shares`/`folder_shares`), csoport-share
(`file_group_shares`/`folder_group_shares`) bármelyik tagolt csoporton
keresztül, és a `scope="group"` fájlok/mappák a tagolt csoportokban — a lejárt
(`expiration_date`) share-ek kiszűrve, a saját tulajdonú elemek kizárva.

---

## 4) Tárhely-kihasználtság lekérdezése — ✅ KÉSZ

A duplikált `used = sum(Files.size_bytes)` számítás (korábban csak az
`upload_service.py`/`file_mutation_service.py` limit-ellenőrzéseiben volt
meg) most egy lekérdezhető endpointként is elérhető:
`StorageLimitService.get_usage` (`services/files/storage_limit_service.py`).

- `POST /v1/files/storage/usage` — `{ Bearer, scope: "private" | "group", group_id? }`
  → `StorageUsageResponse`: `{ scope, target_id, used_bytes, limit_bytes }`.
  Csoport esetén a hívónak tagnak kell lennie (`PermissionDeniedError`
  egyébként). `limit_bytes: null` = nincs beállított korlát.

---

## 5) Tömeges megosztás — ✅ KÉSZ

`FileShareService.share_with_group_bulk` (`services/files/share_service.py`),
`POST /v1/files/share/group/bulk` — `{ Bearer, file_ids: string[] (max 100), group_id, can_view, can_download, can_edit, can_delete, can_share, expiration_date? }`
→ `FileShareGroupBulkResponse`: `{ group_id, succeeded: string[], failed: [{ file_id, reason }] }`.

Nem tranzakciós minden-vagy-semmi, hanem **best-effort, per-fájl státusszal**:
belül egyszerűen N-szer meghívja a meglévő `share_with_group`-ot, és minden
`HTTPException`-t (403/404/422 stb.) elkap és a `failed` listába rak — ez
felel meg annak, ahogy az egyes `share/group` hívás is egy fájlra hibázna, nem
az egész kérésre.

---

## Összegzés

| # | Funkció | Állapot |
|---|---|---|
| 1 | Mappák | ✅ Kész, `/v1/folders/*` |
| 2 | Csillagozás/kedvencek | ✅ Kész, `/v1/files/star`+`/unstar`+`/starred/list`, `/v1/folders/star`+`/unstar` |
| 3 | Megosztva velem nézet | ✅ Kész, `/v1/files/shared-with-me/list` |
| 4 | Tárhely-kihasználtság lekérdezés | ✅ Kész, `/v1/files/storage/usage` |
| 5 | Tömeges megosztás | ✅ Kész, `/v1/files/share/group/bulk` |

Mind az 5 pont bekötésre vár a frontendben — a bal navigációs sáv
"Csillagozott", "Megosztva velem" és tárhely-sáv elemei, a mappa-navigáció és
a tömeges megosztás UI-ja mind a fenti végpontokra épülhet.

**Fontos:** ez a munkamenet nem futtatta le az `alembic upgrade head`
migrációt — a `c4d5e6f7a8b9` revízió indításkor (`main.py` induláskor futtatja
a migrációkat) automatikusan lefut, de éles/staging adatbázison ellenőrizni
kell, hogy ez lefutott-e, mielőtt a fenti végpontokat a frontend éles
forgalommal hívja.
