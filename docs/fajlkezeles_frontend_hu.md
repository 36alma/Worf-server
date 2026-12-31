# Fájlkezelés – Frontend integrációs dokumentáció

Ez a dokumentum a backend jelenlegi kódja alapján készült (`app/api/v1/files_route.py`,
`app/services/files/*`, `app/schemas/IN/files.py`, `app/schemas/OUT/files.py`,
`app/models/files/*`). Célja, hogy a frontend csapat ez alapján implementálja a teljes
fájlkezelési funkciót: melyik API-t mikor, milyen sorrendben és miért kell hívni.

> **Előfeltétel:** a fájlkezelés csak akkor él, ha a backend `STORAGE_PROVIDER` környezeti
> változója be van állítva (`minio` / `s3` / `r2`). Ha nincs, a `/v1/files/*` route-ok
> egyáltalán nincsenek mountolva (404-et kapsz mindenre).

---

## Fázis 0 válaszok (backend-egyeztetés)

A frontend csapat `Fázis 0` blokkolóira az alábbi válaszok/változtatások születtek:

1. **Fájllista végpont** — megvalósítva, ld. 6. pont. Nem `GET`, hanem `POST /v1/files/list`
   lett, a domain domináns POST + body-`Bearer` mintáját követve — `GET` kérésben böngészőből
   (fetch) technikailag nem küldhető JSON body, úgyhogy az eredeti javaslat nem lett volna
   kivitelezhető.
2. **Tulajdonos-jelzés** — `is_owner: bool` mező bekerült a `FileMetadataResponse`-ba (7. pont)
   és az új fájllista válasz minden elemébe (6. pont) — nincs szükség 403-alapú fallback
   trükkre a megosztás-panel elrejtéséhez.
3. **Nav-guard** — megerősítve: a globális "Fájlok" és a csoport "Fájlok" fül **guard nélkül**
   jeleníthető meg minden bejelentkezett/csoporttag usernek. A Files domain sehol nem használ
   RBAC permission-t a sima hozzáféréshez (upload/download/lista/törlés/megosztás) — csak a
   2 admin storage-limit végpont védett (10. pont). A hozzáférést a backend mindenhol
   futásidejű ownership/tagság/megosztás-ellenőrzéssel kényszeríti ki, nem statikus role
   permission-nel.
4. **Object store CORS** — a backend induláskor automatikusan szinkronizálja a tárolóbucket
   CORS szabályait az `ALLOWED_ORIGINS` env változóval, ugyanazzal a listával, amit az API
   CORS middleware-e is használ. A frontend dev originjét (pl. `http://localhost:3000`) csak
   az `ALLOWED_ORIGINS`-ba kell felvenni a backend `.env`-jében — külön bucket-oldali
   CORS-konfigurációt nem kell kérni/beállítani.

> **Extra találat feltöltésellenőrzés közben:** a `GET /v1/files/trash` végpont korábban
> **titkosítatlan** UUID-t adott vissza `id` mezőként, miközben `restore`/`permanent-delete`
> a titkosított `file_id` formátumot várja — emiatt a kuka-listából érkező `id` visszaküldése
> ezekre a végpontokra mindig `422`-t adott volna. Ez javítva lett: a `trash` válasz `id`
> mezője mostantól ugyanaz a titkosított formátum, mint minden más `file_id`/`id` a doksiban,
> közvetlenül visszaküldhető a `restore`/`permanent-delete` hívásokban.

> **Új: kép-thumbnail/preview** — kép fájloknál (`jpg`/`png`/`webp`/`gif`) a backend a
> `upload/complete` után **háttérben** legenerál egy ~300×300-as thumbnailt és egy ~1600px
> széles preview-t (WebP, EXIF nélkül), amiket a `GET /v1/files/{file_id}/thumbnail` és
> `/{file_id}/preview` végpontokon lehet lekérdezni. Részletek: 13. pont.

---

## 1) Architektúra dióhéjban

- A **tényleges fájltartalom** nem a Worf API-n megy át — a kliens közvetlenül az
  objektumtárolóba (MinIO/S3/R2) tölt fel egy **presigned POST URL**-lel, és onnan tölt le egy
  **presigned GET URL**-lel. A backend csak a metaadatokat (`files` tábla), a jogosultságot,
  a tárhelykorlátot és az audit naplót kezeli.
- A `file_id`/`id`, amit a frontend lát, **soha nem a nyers UUID**, hanem egy AES-GCM-mel
  titkosított, URL-safe Base64 string (`services/files/utils/get/files_id.py`). Ezt kliens
  oldalon **nem szabad dekódolni, generálni vagy módosítani** — mindig azt az értéket kell
  visszaküldeni, amit a szerver adott.
- Két scope létezik egy fájlnál: `"private"` (csak a tulajdonosé) és `"group"` (egy adott
  csoporthoz kötött, a csoporttagok hozzáférnek). Emellett egy `"private"`/`"group"` fájl is
  megosztható utólag **csoportokkal** (`share/group/*` végpontok).
- Törlés = **soft delete** (kuka/trash), a fájl `deleted_at` mezőt kap, majd onnan
  visszaállítható (`restore`) vagy véglegesen törölhető (`permanent-delete`, ami az
  objektumtárolóból is töröl).
- Minden művelet **audit naplózásra** kerül (`files_audit_logs` / `files_audit_metadata`),
  ami lekérdezhető a frontendről is.
- A böngészőből az objektumtárolóba (presigned POST, 4.2 pont) küldött feltöltéshez a backend
  induláskor automatikusan beállítja a bucket CORS szabályait az `ALLOWED_ORIGINS`
  env-változó alapján — a frontend originjét csak ide kell felvenni, külön infra-lépés nem kell.

---

## 2) Globális szabályok minden `/v1/files/*` híváshoz

| Szabály | Részlet |
|---|---|
| **Base path** | `/v1/files` |
| **Autentikáció** | A legtöbb végpontnál a `Bearer` token **a JSON body-ban** megy, nem `Authorization` headerben (kivétel: `GET /v1/files/dl/{download_token}`, ami magát a download tokent használja, illetve `GET /v1/files/trash`, ahol az `Authorization: Bearer <token>` header kell). |
| **Content-Type** | `application/json`, kivéve magát a fájlfeltöltést (lásd 4. pont), ami `multipart/form-data`. |
| **Rate limit** | Minden POST/GET végponton `20 kérés / 5 perc`, kivéve `GET /v1/files/dl/{token}`: `5 kérés / 1 perc`, valamint `POST /v1/files/upload/start` és `upload/complete`: `1000 kérés / 5 perc` (`POST /v1/folders/create`: `200 kérés / 5 perc`). |
| **Ismeretlen mezők** | A request body-k `extra="forbid"` módban vannak — plusz mezőt küldeni **hibát** dob. |
| **`file_id`/`id`** | Mindig a szervertől kapott titkosított string, sosem a nyers UUID. |

### Hibaválaszok (mindenhol egységesek)

| HTTP kód | Mikor | Tipikus `detail` |
|---|---|---|
| `401` | Hiányzó/érvénytelen/lejárt Bearer token | `Authentication failed.` / `Invalid or expired token.` |
| `403` | Bejelentkezve van, de nincs jogosultsága az adott fájlhoz/csoporthoz/művelethez | `Permission denied.` |
| `404` | A fájl/csoport/felhasználó nem létezik (vagy nincs a kukában) | `Record not found.` |
| `413` | Tárhelykorlát elérve, vagy a fájl túl nagy | `User storage limit reached.` / `Group storage limit reached.` / `A fájl túl nagy.` |
| `415` | A feltöltött tartalom valós MIME-típusa nem engedélyezett | `File type not allowed.` |
| `422` | Validációs hiba (rossz formátum, tiltott karakter a fájlnévben, hibás `file_id`/`group_id`/`scope`) | `Validation failed.` |
| `429` | Rate limit túllépve | — |

**Fontos:** a `422`/`415` hibáknál a frontendnek **felhasználóbarát üzenetet kell megjelenítenie**,
mert a `detail` mező generikus (nem tartalmazza pl. hogy melyik karakter volt hibás).

---

## 3) Korlátozások, amikre a feltöltő UI-nak fel kell készülnie

- **Max fájlméret:** 25 MB (`MAX_FILE_SIZE_BYTES`). Ezt kliens oldalon is érdemes leellenőrizni
  feltöltés előtt (UX), de a szerver (presigned POST `content-length-range` feltétel +
  utólagos ellenőrzés) mindenképp kikényszeríti.
- **Engedélyezett MIME-típusok** (a **tényleges tartalom** alapján, nem a kliens által küldött
  `mime_type` alapján dől el!):
  `application/pdf`, `image/jpeg`, `image/png`, `image/webp`, `image/gif`, `text/plain`,
  `text/csv`, `application/json`,
  `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet` (.xlsx),
  `application/vnd.openxmlformats-officedocument.wordprocessingml.document` (.docx).
  Minden más típus (pl. futtatható fájl, HTML, SVG, ZIP) **415-tel elutasításra kerül a
  `upload/complete` lépésben**, még akkor is, ha a feltöltés az objektumtárolóba sikeres volt —
  ilyenkor a fájl rekord és az objektum is törlődik.
- **Fájlnév szabályok** (`filename` a `upload/start`-nál, `original_name` a
  `upload/complete`-nél): 1–255 karakter, **nem tartalmazhat** `..`, `/`, `\`-t, csak
  `a-zA-Z0-9._-()` és szóköz engedélyezett. Ajánlott: a frontend már kiválasztáskor
  szűrje/figyelmeztessen, ne csak a szerver hibájából derüljön ki.
- **`scope`:** csak `"private"` vagy `"group"` lehet. `"group"` esetén kötelező a `group_id`,
  és a felhasználónak tagnak kell lennie az adott csoportban.
- **Kép fájlok extra korlátai** (`image/jpeg`, `image/png`, `image/webp`, `image/gif` — a
  valós, `upload/complete`-nél sniffelt MIME alapján dől el, hogy egy fájl "kép"-nek számít-e):
  - **max. 20 MB** (szigorúbb, mint az általános 25 MB-os limit) — ha nagyobb, `upload/complete`
    `413`-at ad, és a fájl (rekord + objektum) törlődik, elölről kell kezdeni a feltöltést.
  - **max. 40 millió pixel** (szélesség × magasság) — ez a decompression-bomb védelem: kis
    fájlméretű, de irdatlan felbontású kép is elutasításra kerül. Hiba esetén `422`
    (`Image resolution too large.`), a fájl szintén törlődik.
  - A formátumot a **tényleges tartalom** dönti el (Pillow `img.verify()` + formátum-lista),
    nem a kiterjesztés vagy a kliens `mime_type`-ja — egy átnevezett, nem-kép fájl `422`-t kap
    (`Uploaded file is not a valid image.`).

---

## 4) Fájlfeltöltés folyamata (3 lépés)

A feltöltés **sosem megy át a Worf API-n** — a fájl bájtjait közvetlenül az objektumtárolóba
kell POST-olni.

### 4.1 `POST /v1/files/upload/start`

Feltöltés előkészítése: létrehozza a fájl DB-rekordot, ellenőrzi a jogosultságot és a
tárhelykorlátot, és ad egy presigned POST URL-t + mezőket.

**Body (`UploadStart`):**

| Mező | Típus | Kötelező | Megjegyzés |
|---|---|---|---|
| `Bearer` | string | igen | access token |
| `filename` | string | igen | ld. 3. pont szabályai |
| `mime_type` | string | igen | kliens által vélt típus — csak tájékoztató, a valós ellenőrzés a `complete`-nél történik |
| `scope` | string | igen | `"private"` vagy `"group"` |
| `group_id` | string (UUID) | csak ha `scope="group"` | a felhasználónak tagnak kell lennie |

**Válasz (`UploadStartResponse`):**

```json
{
  "upload_id": "…",
  "presigned_post_url": "https://…",
  "presigned_post_fields": { "key": "…", "policy": "…", "x-amz-…": "…" },
  "file_id": "titkosított-string",
  "expires_in": 3600
}
```

**Hibák:** `403` (nem tag a csoportban) · `404` (nincs ilyen csoport) · `413` (user/csoport
tárhelykorlát elérve — ez **még a feltöltés előtt** ellenőrzésre kerül) · `422` (rossz
`filename`/`scope`/`group_id`).

### 4.2 Közvetlen feltöltés az objektumtárolóba

A frontend a kapott `presigned_post_url`-re küld egy **`multipart/form-data` POST**-ot, ahol
**minden** `presigned_post_fields` kulcs-érték párt form mezőként kell beküldeni, és a `file`
mezőnek **utoljára** kell szerepelnie, a tényleges fájl tartalmával:

```js
const form = new FormData();
Object.entries(presigned_post_fields).forEach(([k, v]) => form.append(k, v));
form.append("file", fileBlob);
await fetch(presigned_post_url, { method: "POST", body: form });
```

Ez a hívás **közvetlenül a MinIO/S3/R2 végpontra** megy, nem a Worf API-ra, és nem kap Bearer
tokent — a jogosultságot maga a presigned URL biztosítja (1 órán belül érvényes, méretkorlátra
kikényszerítve). A böngésző cross-origin POST-ját a bucket CORS szabálya engedi, amit a backend
induláskor automatikusan beállít (ld. Fázis 0 válaszok, 4. pont) — ha ez a hívás CORS hibával
elszáll, először azt ellenőrizd, hogy a frontend origin szerepel-e a backend `ALLOWED_ORIGINS`
env-változójában.

### 4.3 `POST /v1/files/upload/complete`

Ez véglegesíti a feltöltést: leellenőrzi, hogy az objektum tényleg megérkezett, a **valós**
tartalom alapján (nem a kliens `mime_type`-ja alapján!) megállapítja a MIME-típust, és ha nem
engedélyezett, mindent visszavon.

**Body (`UploadComplete`):** `Bearer`, `upload_id`, `file_id` (a `upload/start` válaszából),
`original_name` (ugyanazok a névszabályok, mint a `filename`-nél).

**Válasz (`UploadCompleteResponse`):** `file_id`, `original_name`, `mime_type`, `size_bytes`.

**Hibák:** `404` (`Uploaded object not found.` — ha a 4.2 lépés nem történt meg, vagy más
kulcsra töltött fel a kliens) · `415` (`File type not allowed.` — a rekord és az objektum
ekkor törlődik, **a feltöltést elölről kell kezdeni**) · `413`/`422` (kép-specifikus limitek,
ld. 3. pont) · `403`/`404` (nincs hozzáférés a fájlhoz — IDOR védelem).

**Frontend flow ajánlás:** `upload/start` → progress bar mellett multipart POST a 4.2 szerint →
sikeres feltöltés után azonnal `upload/complete`. Ha bármelyik lépés hibázik, a UI jelezze,
hogy a feltöltés sikertelen, és engedje újrapróbálni az elejétől (`upload/start`-tól).

**Ha a feltöltött fájl kép:** az `upload/complete` válasza **nem várja meg** a
thumbnail/preview generálást — az a háttérben fut (ld. 13. pont). A UI-nak `upload/complete`
után egyből mutatnia kell a fájlt "feldolgozás alatt" placeholderrel, és vagy pollozni kell a
`metadata` végpontot, vagy közvetlenül a thumbnail végpontot (ami maga jelzi, ha még nem kész).

---

## 5) Letöltés folyamata (2 lépés)

A letöltés is **presigned URL-en** keresztül történik, de egy köztes, egyszer használatos,
Redis-alapú tokennel (`services/files/token_service.py`), hogy a presigned URL ne szivárogjon
ki közvetlenül a JSON válaszban.

### 5.1 `POST /v1/files/download/request`

**Body (`FileDownload`):** `Bearer`, `file_id`.

**Válasz (`DownloadRequestResponse`):** `download_token`, `expires_in` (3600 mp).

**Hibák:** `403` (nincs hozzáférés — csak a tulajdonos, a `group` scope csoport tagjai, vagy
akikkel a fájlt megosztották, ld. 9. pont) · `404` · `422`.

### 5.2 `GET /v1/files/dl/{download_token}`

A frontend egyszerűen navigál/redirectel erre az URL-re (pl. `window.location.href = ...` vagy
egy `<a href>`), **nem** `fetch`-csel kell hívni, mert `302`-t ad vissza a tényleges presigned
GET URL-re, amit a böngésző automatikusan követ, és a fájl letöltésre kényszerítve érkezik
(`Content-Disposition: attachment` — sosem nyílik meg inline, még kép/HTML esetén sem).

**Fontos korlátok:**
- A token **egyszer használatos** — ha kétszer hívod, a második `401`-et kap
  (`Invalid or expired download token.`).
- A token **az igénylő IP-címéhez kötött** — ha más IP-ről váltják be, `401`.
- A `download/request` és a `dl/{token}` hívás között max. **1 óra** telhet el (token TTL), a
  beváltás után kapott presigned URL pedig már csak **60 másodpercig** érvényes — tehát a
  frontendnek a `download/request` hívást **közvetlenül** a letöltés indítása előtt kell
  csinálnia, nem előre "cache-elve".

---

## 6) Fájllista lekérdezése

### `POST /v1/files/list`

**Body (`FileList`):**

| Mező | Típus | Kötelező | Megjegyzés |
|---|---|---|---|
| `Bearer` | string | igen | access token |
| `scope` | string | nem (alapértelmezett `"private"`) | `"private"` vagy `"group"` |
| `group_id` | string (UUID) | csak ha `scope="group"` | a felhasználónak tagnak kell lennie a csoportban |
| `offset` | int | nem (alapértelmezett `0`) | `>= 0` |
| `limit` | int | nem (alapértelmezett `20`) | `1–100` |

- **`scope="private"`** (alapértelmezett, "saját fájlok" nézet): csak a hívó felhasználó
  saját, `private` scope-ú, nem törölt fájljai — a `group` scope-ú vagy más által megosztott
  fájlok itt **nem** jelennek meg.
- **`scope="group"`**: a megadott csoport nem törölt fájljai — ez magába foglalja a csoport
  saját feltöltésű (`scope="group"`, `group_id` egyezik) fájljait **és** minden olyan fájlt
  (bármely eredeti tulajdonostól/scope-tól), amit külön **megosztottak** ezzel a csoporttal
  (`share/group`, ld. 9. pont). A hívónak tagnak kell lennie a csoportban, különben `403`.

**Válasz (`FileListResponse`):** `items[]` (`id`, `original_name`, `mime_type`, `size_bytes`,
`scope`, `uploaded_at`, `is_owner`), `total`, `offset`, `limit`.

**Hibák:** `403` (nem tag a megadott csoportban) · `422` (rossz `scope`/`group_id` formátum,
vagy hiányzó `group_id` `scope="group"` mellett).

**Frontend flow ajánlás:** két nézet — "Saját fájlok" tab: `scope` nélkül (vagy explicit
`"private"`) hívva; csoportonként egy "Fájlok" tab: `scope="group"` + az adott `group_id`-vel.
A lapozáshoz `offset`/`limit`, `limit` felső korlátja `100`.

---

## 7) Fájl metaadat lekérdezése

### `POST /v1/files/metadata`

**Body (`FileMetadata`):** `Bearer`, `file_id`.

**Válasz (`FileMetadataResponse`):** `file_id`, `original_name`, `mime_type`, `size_bytes`,
`uploaded_at` (ISO timestamp), `scope`, `is_owner`, `thumbnail_status`, `width`, `height`.

Ugyanaz a hozzáférés-ellenőrzés vonatkozik rá, mint a letöltésre (tulajdonos / csoporttag /
megosztott csoport tagja). Az `is_owner` mezőt érdemes felhasználni annak eldöntésére, hogy a
megosztás-panel (9. pont) megjelenjen-e a fájl részletei mellett.

`thumbnail_status`/`width`/`height` csak kép fájloknál van kitöltve (nem-kép fájloknál
`thumbnail_status: "none"`, `width`/`height: null`) — ld. 13. pont a jelentésükről és a
pollozási stratégiáról.

---

## 8) Törlés, kuka (trash), visszaállítás, végleges törlés

### 8.1 `POST /v1/files/delete`

Soft delete — a fájl a kukába kerül (`deleted_at` beállítva), az objektum **megmarad** a
tárolóban.

**Body (`FileDelete`):** `Bearer`, `file_id`. **Válasz:** `file_id`, `message: "File moved to trash."`.

Csak a tulajdonos vagy jogosult fél törölheti (ugyanaz az access-check, mint fent).

### 8.2 `GET /v1/files/trash?offset=0&limit=20`

A **saját** kukába eső fájlok listája (csak a `Bearer`, aki hívja — **csak a saját tulajdonú**
fájlokat listázza, csoportban megosztottakat nem).

> **Eltérés a többi végponttól:** itt a token az `Authorization: Bearer <token>` headerben
> megy, nem body-ban! A `offset`/`limit` query paraméter (nincs felső korlát a `limit`-re a
> backendben, de UX-ből érdemes ésszerű lapméretet — pl. 20–50 — használni).

**Válasz (`TrashListResponse`):** `items[]` (`id`, `original_name`, `mime_type`, `size_bytes`,
`scope`, `deleted_at`, `uploaded_at`), `total`, `offset`, `limit`. Az `id` a titkosított
formátum — közvetlenül visszaküldhető a `restore`/`permanent-delete` hívásokban (`file_id`
mezőként).

### 8.3 `POST /v1/files/restore`

**Body (`FileRestoreRequest`):** `Bearer`, `file_id`. Csak a **tulajdonos** tudja visszaállítani
egy olyan fájlt, ami **jelenleg a kukában van** (`404`, ha nincs ott). A `deleted_at` nullázódik.

**Válasz (`FileRestoreResponse`):** `id`, `original_name`, `deleted_at: null`.

### 8.4 `POST /v1/files/permanent-delete`

**Body (`FilePermanentDeleteRequest`):** `Bearer`, `file_id`. **Véglegesen** töröl — az
objektumot is törli a tárolóból, és a DB rekordot is. **Nem szükséges, hogy előtte a kukában
legyen** — bármely saját fájl végleg törölhető ezzel közvetlenül is. Nincs visszavonás, a
frontendnek erős megerősítő dialógust kell mutatnia (pl. "Ez véglegesen törli a fájlt, nem
vonható vissza").

**Válasz:** `status: "permanently_deleted"`, `file_id`.

**Ajánlott UI flow:** Fájllista → törlés gomb → `delete` (kuka) → Kuka nézet → "Visszaállítás"
(`restore`) vagy "Végleges törlés" (`permanent-delete`, megerősítéssel).

---

## 9) Megosztás csoporttal

> A DB-sémában létezik egyéni felhasználóval való megosztás tábla is (`files_shares` /
> `FileSharesModel`, `view_permission`/`edit_permission` mezőkkel), de **jelenleg nincs hozzá
> API végpont** — csak **csoportos** megosztás érhető el a frontend számára. Ha a termék
> igényli az egyéni megosztást, az backend fejlesztést igényel, ne feltételezze a frontend,
> hogy létezik.

Minden share végpontnál **csak a fájl tulajdonosa** jogosult (nem elég csoporttagnak lenni).

### 9.1 `POST /v1/files/share/group`

**Body (`FileShareWithGroup`):** `Bearer`, `file_id`, `group_id`.
**Válasz:** `file_id`, `group_id`, `group_name`, `shared_with_count`, `shared_at`.
**Hibák:** `403` (nem a tulajdonos) · `404` (fájl/csoport nem létezik) · `422` (már meg van
osztva ezzel a csoporttal — `"File is already shared with this group."`).

Megosztás után a csoport **minden** tagja hozzáfér a fájlhoz (metadata, download, lista,
audit log olvasás — a `_check_file_access`, illetve a 6. pontban leírt fájllista is a
`files_group_shares` táblát nézi).

### 9.2 `POST /v1/files/share/group/revoke`

**Body (`FileShareRevoke`):** `Bearer`, `file_id`, `group_id`. Visszavonja a megosztást.
**Válasz:** `status: "revoked"`, `file_id`, `group_id`. **Hiba:** `404`, ha nem is volt
megosztva azzal a csoporttal.

### 9.3 `POST /v1/files/share/group/list`

**Body (`FileShareGroupList`):** `Bearer`, `file_id`. Visszaadja, mely csoportokkal van
megosztva a fájl.
**Válasz (`FileShareGroupListResponse`):** `file_id`, `groups[]` (`group_id`, `group_name`,
`shared_at`, `expiration_date` — ez utóbbi jelenleg mindig `null`, mert lejárati dátum
beállítására **nincs** API, csak a DB séma támogatja).

---

## 10) Tárhelykorlát beállítása (admin funkció)

Csak `root`/`admin` role-lal rendelkező felhasználóknak érhető el
(`files.storage.limit.user.set`, `files.storage.limit.group.set` permission,
`@RequiredPermissions` dekorátorral védve — a frontendnek a jogosultság-mátrix alapján kell
elrejtenie ezt a UI-t, ld. `docs/permissions_frontend_hu.md`). Ez az **egyetlen** két
végpont a Files domainben, ami RBAC permission-nel védett — minden más fájl-végpont
ownership/tagság alapján dönt (ld. Fázis 0 válaszok, 3. pont).

### 10.1 `POST /v1/files/storage/limit/user`

**Body (`SetStorageLimit`):** `Bearer`, `target_id` (user UUID), `limit_bytes` (int vagy
`null` = nincs limit), `scope: "user"` (a mező kötelező, de a route maga már user-specifikus).
**Válasz (`SetStorageLimitResponse`):** `target_id`, `target_type: "user"`, `limit_bytes`.

### 10.2 `POST /v1/files/storage/limit/group`

Ugyanaz, csak csoportra (`target_id` = group UUID, `target_type: "group"` a válaszban).

**Megjegyzés a UI-nak:** a limit ellenőrzés **csak feltöltéskor** (`upload/start`) fut le, az
aktuálisan felhasznált tárhely a **nem törölt** (`deleted_at IS NULL`) fájlok
`size_bytes`-jainak összege — tehát ha egy user eléri a limitet, elég kuka-tartalmat véglegesen
törölnie (8.4), a soft-delete (8.1) **önmagában nem szabadít fel helyet**, amíg a fájl a
kukában van. Ezt érdemes a felhasználónak is jelezni ("A törölt fájlok még foglalják a
helyet, amíg véglegesen nem törlöd őket").

---

## 11) Audit napló

### `POST /v1/files/audit/log`

**Body (`FileAuditLogRequest`):** `Bearer`, `file_id`, `offset` (default 0), `limit` (default
20).

**Jogosultság:** a fájl tulajdonosa, vagy akivel **egyénileg** meg van osztva
`view_permission=true`-val (ld. 9. pont megjegyzése — ez a mechanizmus a DB-ben létezik, de
API-n keresztül nem állítható be jelenleg, tehát a gyakorlatban **csak a tulajdonos** fér hozzá
ehhez a végponthoz, amíg nincs egyéni megosztás API).

**Válasz (`FileAuditLogResponse`):** `items[]` (`id`, `file_id`, `user_id`, `action`,
`ip_address`, `timestamp`, `metadata[]` — kulcs-érték párok, pl. `filename`, `status`,
`size_bytes`, `group_id`, `group_name`), `total`, `offset`, `limit`.

**Naplózott `action` értékek, amikkel a frontendnek számolnia kell a megjelenítésnél:**
`upload` (kétszer is bekerül: indításkor és sikeres befejezéskor, más `metadata`-val),
`download`, `delete`, `restore`, `share_group`, `revoke_share_group`.

Hasznos pl. egy "Fájl előzmények" panelhez a fájl részletei mellett.

---

## 12) Végpontok összefoglaló táblázata

| Végpont | Metódus | Auth hely | Kinek | Cél |
|---|---|---|---|---|
| `/v1/files/upload/start` | POST | body `Bearer` | bejelentkezett user | feltöltés előkészítése, presigned POST |
| *(objektumtároló URL)* | POST | presigned URL | — | tényleges fájl bájtok feltöltése |
| `/v1/files/upload/complete` | POST | body `Bearer` | tulajdonos | feltöltés véglegesítése, MIME validáció |
| `/v1/files/download/request` | POST | body `Bearer` | tulajdonos/csoporttag/megosztott | egyszer használatos letöltési token |
| `/v1/files/dl/{token}` | GET | maga a token | — | 302 redirect a presigned GET URL-re |
| `/v1/files/list` | POST | body `Bearer` | bejelentkezett user/csoporttag | saját vagy csoport fájllista |
| `/v1/files/metadata` | POST | body `Bearer` | tulajdonos/csoporttag/megosztott | fájl metaadatok |
| `/v1/files/delete` | POST | body `Bearer` | tulajdonos/csoporttag/megosztott | kukába helyezés |
| `/v1/files/trash` | GET | **header** `Authorization` | tulajdonos | saját kuka listázása |
| `/v1/files/restore` | POST | body `Bearer` | tulajdonos | visszaállítás a kukából |
| `/v1/files/permanent-delete` | POST | body `Bearer` | tulajdonos | végleges törlés |
| `/v1/files/audit/log` | POST | body `Bearer` | tulajdonos (gyakorlatban) | fájl audit előzmények |
| `/v1/files/share/group` | POST | body `Bearer` | tulajdonos | megosztás csoporttal |
| `/v1/files/share/group/revoke` | POST | body `Bearer` | tulajdonos | megosztás visszavonása |
| `/v1/files/share/group/list` | POST | body `Bearer` | tulajdonos | megosztott csoportok listája |
| `/v1/files/storage/limit/user` | POST | body `Bearer` + permission | admin/root | user tárhelykorlát |
| `/v1/files/storage/limit/group` | POST | body `Bearer` + permission | admin/root | csoport tárhelykorlát |
| `/v1/files/{file_id}/thumbnail` | GET | **header** `Authorization` | tulajdonos/csoporttag/megosztott | ~300×300 thumbnail (WebP) |
| `/v1/files/{file_id}/preview` | GET | **header** `Authorization` | tulajdonos/csoporttag/megosztott | ~1600px széles preview (WebP) |

---

## 13) Kép-thumbnail és preview

Kép fájloknál (a `upload/complete`-nél sniffelt valós MIME `image/jpeg`/`image/png`/
`image/webp`/`image/gif` egyike) a backend automatikusan generál két származtatott verziót:

- **thumbnail** — kb. 300×300 px, arány megtartva, WebP, ~80-as minőség (kis előnézeti kép,
  pl. fájllista/rács nézethez).
- **preview** — kb. 1600 px széles (ha az eredeti ennél keskenyebb, az eredeti méret marad),
  WebP, ~80-as minőség (nagyított nézet/lightbox-hoz).

Mindkét verzió **EXIF-mentes** — az esetleges GPS-koordináták és eszközadatok eltávolításra
kerülnek, az orientáció viszont előbb alkalmazásra kerül (a kép nem fordul el).

### 13.1 Mikor készül el?

A generálás **aszinkron**, `upload/complete` után indul háttérben, és **nem blokkolja** a
feltöltési választ. A folyamat:

```
upload/complete (kép validálva, thumbnail_status="pending")
        │
        ▼   (háttérben, max. 15 mp)
   generálás sikeres ──► thumbnail_status="ready"  (thumbnail/preview lekérhető)
        │
        └─ generálás hibázik/timeout ──► thumbnail_status="failed"
                                          (az EREDETI fájl változatlanul letölthető marad,
                                           csak az előnézeti kép nem érhető el)
```

A `thumbnail_status` lehetséges értékei: `"none"` (nem kép fájl), `"pending"` (feldolgozás
alatt), `"ready"` (kész, lekérhető), `"failed"` (nem sikerült generálni, de az eredeti fájl OK).

**Frontend ajánlás:** feltöltés után jelenítsen meg egy placeholder/spinner-t a
`thumbnail_status` alapján (a `metadata` végpont válaszából, ld. 7. pont), és pollozza pár
másodpercenként, amíg `"ready"`/`"failed"` nem lesz — vagy egyszerűbben: hívja közvetlenül a
`GET /{file_id}/thumbnail`-t, ami maga jelzi a `202`-es válasszal, ha még nincs kész (ld.
alább), így külön `metadata`-pollozás sem feltétlenül szükséges.

### 13.2 `GET /v1/files/{file_id}/thumbnail` és `GET /v1/files/{file_id}/preview`

> **Eltérés a domain többi végpontjától:** itt is (mint a `trash`-nél) az
> `Authorization: Bearer <token>` **header** kell, nem body — mivel `GET` kérés, nincs JSON body.

Ugyanaz a hozzáférés-ellenőrzés vonatkozik rá, mint a letöltésre/metaadatra (tulajdonos /
csoporttag / megosztott csoport tagja) — `403`/`404` ugyanúgy, mint a többi végpontnál.

**Ha a kép kész (`thumbnail_status="ready"`):** `200`, a nyers kép bájtjaival tér vissza.

| Header | Érték |
|---|---|
| `Content-Type` | `image/webp` |
| `X-Content-Type-Options` | `nosniff` |
| `Cache-Control` | `private, max-age=86400` |
| `Content-Disposition` | **nincs beállítva** — a böngésző inline jeleníti meg (nem letöltésre kényszerít, ellentétben az 5.2 pontban leírt `dl/{token}` végponttal) |

Emiatt ez a két végpont **közvetlenül** használható `<img src="...">`-ként is, ha a kérés
GET-tel, `Authorization` headerrel megy (pl. `fetch` + `URL.createObjectURL(blob)`, mert sima
`<img src>`-be nem tehető egyéni header).

**Ha még nincs kész vagy nem sikerült:** `202 Accepted`, JSON body:

```json
{ "status": "pending" }
```

(`status` értéke `"pending"`, `"failed"` vagy `"none"` lehet — ugyanaz a jelentés, mint a
`thumbnail_status` mezőnél a 7. pontban.) A UI ezt placeholder/hibaikon megjelenítésére
használhatja, `"pending"` esetén érdemes rövid időn belül újrapróbálni.

**Cache-elés:** mivel a generált kép tartalma nem változik (`ready` után stabil), a
`Cache-Control: private, max-age=86400` fejléc miatt a böngésző 24 órán át cache-elheti — nem
kell saját cache-busting trükköt alkalmazni, kivéve ha egy fájlt törölnek/cserélnek (ilyenkor
úgyis más `file_id` tartozik az új fájlhoz).

---

## 14) Javasolt frontend komponens-felosztás

1. **Feltöltő widget** — 4. pont folyamata, progress bar, hibakezelés `413`/`415`/`422`-re,
   kliens oldali előszűrés (méret, fájlnév karakterek) UX gyorsításhoz. Kép fájlnál a sikeres
   `upload/complete` után induljon a 13.1 pontban leírt "feldolgozás alatt" állapot.
2. **Fájllista / fájlnézet** — `list` (6. pont, saját/csoport tab) + `metadata` +
   `download/request` + `dl/{token}` kombináció egy "Letöltés" gombhoz; `delete` egy "Kukába"
   gombhoz; `is_owner` alapján feltételesen "Megosztás"/"Végleges törlés" akciók. Kép fájloknál
   a `mime_type` alapján `GET /{file_id}/thumbnail`-lel jelenítse meg az előnézeti képet
   (rács/lista nézetben), `GET /{file_id}/preview`-vel pedig egy lightbox/nagy nézetet (13. pont).
3. **Kuka nézet** — `GET /trash` (headeres auth!), `restore`, `permanent-delete` (megerősítő
   dialógussal).
4. **Megosztás panel** (csak `is_owner: true` esetén látszódjon) — `share/group/list`
   betöltéskor, `share/group` / `share/group/revoke` műveletekhez.
5. **Előzmények panel** — `audit/log`, lapozással.
6. **Admin: tárhelykorlát beállítás** — csak a permission-mátrix alapján megjelenítve
   (`files.storage.limit.user.set` / `files.storage.limit.group.set`), `storage/limit/user`
   és `storage/limit/group` hívásokkal.
