# Fájl átnevezés / mozgatás / másolás + nyilvános link-megosztás – Frontend integrációs dokumentáció

Ez a dokumentum a `docs/fajlkezeles_frontend_hu.md` kiegészítése: azt az új
funkcionalitást írja le, ami korábban hiányzott a fájlkezelésből — fájl
átnevezése, mozgatása mappák között, másolása, valamint egy fájlhoz tartozó
**nyilvános, hitelesítés nélkül elérhető** megosztási link létrehozása,
listázása és visszavonása.

> **Előfeltétel:** ugyanaz, mint a fájlkezelés többi részénél — a
> `STORAGE_PROVIDER` env változó be kell legyen állítva (`minio`/`s3`/`r2`),
> különben a `/v1/files/*` route-ok nincsenek mountolva.

> **Kapcsolódó dokumentum:** a mappastruktúra (létrehozás, bejárás,
> átnevezés/mozgatás, kuka) már korábban elkészült és él — az ehhez tartozó
> végpontok a `/v1/folders/*` névtérben vannak, ez a dokumentum **nem**
> tárgyalja őket. Az itt leírt fájl-műveletek (`rename`/`move`/`copy`) egy
> fájlt tesznek egy mappába vagy mozgatnak ki egy mappából — magát a
> mappastruktúrát a `/v1/folders/*` végpontok kezelik.

---

## 1) Áttekintés

| Művelet | Végpont | Kinek |
|---|---|---|
| Fájl átnevezése | `POST /v1/files/rename` | tulajdonos, vagy `EDIT` jogkörrel rendelkező megosztott fél |
| Fájl mozgatása mappák között | `POST /v1/files/move` | tulajdonos, vagy `EDIT` jogkörrel rendelkező megosztott fél |
| Fájl másolása | `POST /v1/files/copy` | bárki, akinek `DOWNLOAD` jogköre van a fájlon |
| Nyilvános link létrehozása | `POST /v1/files/share/link/create` | tulajdonos, vagy `SHARE` jogkörrel rendelkező megosztott fél |
| Nyilvános link visszavonása | `POST /v1/files/share/link/revoke` | tulajdonos, vagy `SHARE` jogkörrel rendelkező megosztott fél |
| Nyilvános linkek listázása | `POST /v1/files/share/link/list` | tulajdonos, vagy `SHARE` jogkörrel rendelkező megosztott fél |
| Nyilvános link beváltása | `GET /v1/files/shared/{token}` | **bárki** — nincs hitelesítés |

Minden végpont (a publikus beváltás kivételével) a domain megszokott mintáját
követi: `POST`, JSON body, benne a `Bearer` mezővel, `20 kérés / 5 perc`
rate limit. A publikus beváltás `GET`, nincs `Bearer`, és szigorúbb,
`10 kérés / 1 perc` rate limitje van.

A jogosultság-modell ugyanaz, mint a fájlok/mappák többi részénél
(`docs/fajlkezeles_frontend_hu.md` 1. pont): a hívó akkor férhet hozzá egy
művelethez, ha **tulajdonos**, vagy a fájlon (esetleg a fájlt tartalmazó
mappán, öröklés útján) van érvényes, nem lejárt megosztása a megfelelő
jogkörrel (`can_edit`, `can_download`, `can_share`).

---

## 2) Fájl átnevezése

### `POST /v1/files/rename`

**Body (`FileRename`):**

| Mező | Típus | Kötelező | Megjegyzés |
|---|---|---|---|
| `Bearer` | string | igen | access token |
| `file_id` | string | igen | a szervertől kapott titkosított fájlazonosító |
| `name` | string | igen | 1–255 karakter, nem tartalmazhat `..`, `/`, `\`-t, csak `a-zA-Z0-9._-()` és szóköz — ugyanaz a szabály, mint feltöltéskor a fájlnévnél |

**Válasz (`FileRenameResponse`):** `file_id`, `original_name` (az új név).

**Hibák:** `403` (nincs `EDIT` jogkör) · `404` (fájl nem létezik/törölve van) ·
`422` (érvénytelen `name`).

---

## 3) Fájl mozgatása

### `POST /v1/files/move`

**Body (`FileMove`):**

| Mező | Típus | Kötelező | Megjegyzés |
|---|---|---|---|
| `Bearer` | string | igen | access token |
| `file_id` | string | igen | a mozgatandó fájl |
| `target_folder_id` | string | nem | a cél mappa; **ha hiányzik/`null`, a fájl a gyökérszintre kerül** |

**Válasz (`FileMoveResponse`):** `file_id`, `folder_id` (a beállított cél
mappa, vagy `null` gyökérszint esetén).

**Fontos korlátozás:** a cél mappa `scope`/`group_id`-jének **meg kell
egyeznie** a fájléval — **nem lehet** egy `private` fájlt egy `group` mappába
mozgatni, vagy fordítva. Ez szándékos, jövőbeli döntést igénylő korlátozás
(tulajdonjog/hozzáférés-kérdés csoportváltásnál) — a UI-nak a mappa-választó
dialógusban csak a fájléval egyező scope-ú mappákat érdemes felkínálni, hogy
ne kelljen a `409` hibára támaszkodni.

**Hibák:** `403` (nincs `EDIT` jogkör a fájlon, vagy nincs `UPLOAD` jogkör a
cél mappán) · `404` (fájl vagy cél mappa nem létezik) · `409`
(`"Folder scope/group_id must match the file's scope/group_id."` — scope-váltó
mozgatás) · `422` (érvénytelen `target_folder_id` formátum).

---

## 4) Fájl másolása

### `POST /v1/files/copy`

**Body (`FileCopy`):**

| Mező | Típus | Kötelező | Megjegyzés |
|---|---|---|---|
| `Bearer` | string | igen | access token |
| `file_id` | string | igen | a másolandó (forrás) fájl |
| `target_folder_id` | string | nem | cél mappa; hiányzó/`null` esetén gyökérszintre másol |

**Válasz (`FileCopyResponse`):** `file_id` (az **új**, létrejött másolat
azonosítója — nem egyezik a forráséval), `original_name`, `size_bytes`,
`folder_id`.

**Amit a UI-nak tudnia kell a viselkedésről:**

- A másolás **valódi, teljes duplikátumot** hoz létre a tárolóban (nem
  hivatkozást/copy-on-write-ot) — a másolat mérete **azonnal beleszámít** a
  hívó felhasználó (vagy — ha a cél mappa csoport-scope-ú — a csoport)
  tárhelykorlátjába, ugyanúgy, mintha frissen töltötte volna fel.
- **A másolat tulajdonosa mindig a hívó**, függetlenül attól, hogy ki volt a
  forrás fájl tulajdonosa — tehát ha valaki egy vele megosztott fájlt másol,
  a saját másolatát kapja, amit már ő birtokol és kezel (átnevezheti,
  törölheti, tovább oszthatja).
- A másoláshoz elég `DOWNLOAD` jogkör a forrás fájlon (nem kell tulajdonosnak
  lenni) — ez ugyanaz a jogkör, ami a letöltéshez is kell.
- A cél mappára ugyanaz a scope-egyezési szabály vonatkozik, mint mozgatásnál
  (3. pont).

**Hibák:** `403` (nincs `DOWNLOAD` jogkör a forráson, vagy nincs `UPLOAD`
jogkör a cél mappán) · `404` (forrás fájl vagy cél mappa nem létezik) · `409`
(scope-eltérés a cél mappával) · `413` (`"User storage limit reached."` /
`"Group storage limit reached."` — a **cél** owner/group tárhelykorlátja a
másolandó mérettel megnövelve már túllépné a limitet) · `422` (érvénytelen
`target_folder_id`).

**UX ajánlás:** mivel a `413` a cél felhasználó/csoport kvótájára vonatkozik
(ami eltérhet a forrás tulajdonosáétól), a hibaüzenetet érdemes explicit
"Nincs elég szabad tárhelyed a másolathoz" szövegre fordítani, ne generikus
hibaként kezelni.

---

## 5) Nyilvános link-megosztás

Ez egy **új megosztási mód** a meglévő egyéni/csoportos megosztás
(`docs/fajlkezeles_frontend_hu.md` 9. pont, illetve a `share/user/*`
végpontok) mellett: egy fájlhoz kapható egy **titkos URL**, amit bárki
megnyithat/letölthet **bejelentkezés nélkül**, amíg a link érvényes és
(ha van) ismeri a hozzá tartozó jelszót.

### 5.1 `POST /v1/files/share/link/create`

**Body (`ShareLinkCreate`):**

| Mező | Típus | Kötelező | Megjegyzés |
|---|---|---|---|
| `Bearer` | string | igen | access token |
| `file_id` | string | igen | a megosztandó fájl |
| `permission` | string | nem (alapértelmezett `"download"`) | `"view"` vagy `"download"` |
| `expires_at` | string (ISO dátum-idő) | nem | ha hiányzik, a link **nem jár le** magától (csak kézi visszavonással szűnik meg) |
| `password` | string | nem | 1–128 karakter; ha meg van adva, a beváltáshoz a jelszó is szükséges |

**Válasz (`ShareLinkCreateResponse`):**

```json
{
  "link_id": "titkosított-string",
  "token": "lookup_id.titkos_resz",
  "permission": "download",
  "expires_at": null,
  "has_password": false
}
```

> **Kritikus: a `token` mezőt csak EGYETLEN alkalommal, itt kapod meg.** A
> szerver a titkot **soha nem tárolja plaintext-ben** (Argon2-hash-elve
> kerül adatbázisba), így később **nem kérdezhető le újra** — sem a
> `list`, sem semmilyen más végpont nem adja vissza. Ha a felhasználó
> elveszíti a linket, új linket kell generálni, a régit pedig érdemes
> visszavonni.

A publikus URL-t a frontend így állítja össze:
`{API_BASE_URL}/v1/files/shared/{token}` (a `token` string tartalmazza a
pontot is, ne darabolja/módosítsa a kliens).

- **`permission: "download"`** — a beváltáskor a böngésző letöltésre
  kényszerül (`Content-Disposition: attachment`), ugyanúgy, mint a normál
  `dl/{token}` végpontnál.
- **`permission: "view"`** — a beváltott URL **inline** megnyitható (nincs
  letöltés-kényszer) — ez csak azért biztonságos, mert a tárolt fájl MIME
  típusa mindig a feltöltéskor engedélyezett listából való (soha nem
  HTML/SVG/futtatható tartalom).

**Hibák:** `403` (nincs `SHARE` jogkör a fájlon) · `404` (fájl nem létezik) ·
`422` (érvénytelen `permission`/`expires_at`/`password` formátum).

### 5.2 `POST /v1/files/share/link/list`

**Body (`ShareLinkList`):** `Bearer`, `file_id`.

**Válasz (`ShareLinkListResponse`):** `file_id`, `links[]` — minden elem:
`link_id`, `permission`, `has_password` (bool — **csak azt jelzi, hogy van-e
jelszó, magát a jelszót sosem adja vissza**), `expires_at`, `created_at`,
`access_count`, `last_accessed_at`. **A `token` mező itt sosem szerepel.**

Csak a még **nem visszavont** linkeket listázza — a visszavontak eltűnnek a
listából (nincs "visszavont linkek" archívum a UI-n).

**Hibák:** `403` (nincs `SHARE` jogkör) · `404` (fájl nem létezik).

### 5.3 `POST /v1/files/share/link/revoke`

**Body (`ShareLinkRevoke`):** `Bearer`, `link_id` (a `list`/`create`
válaszból kapott azonosító — **nem** a `token`).

**Válasz (`ShareLinkRevokeResponse`):** `status: "revoked"`, `link_id`.

Visszavonás után a link **azonnal** érvénytelenné válik — a beváltás
(`GET /shared/{token}`) attól kezdve ugyanazt az egységes hibát adja, mint
egy soha nem létezett token (ld. 5.4 pont).

**Hibák:** `403` (nincs `SHARE` jogkör) · `404` (a link nem létezik, vagy már
korábban vissza lett vonva).

### 5.4 `GET /v1/files/shared/{token}`

**Ez az egyetlen hitelesítés nélküli végpont ebben a dokumentumban.** A
frontend egyszerűen navigál/redirectel erre az URL-re — **nem** `fetch`-csel
kell hívni —, mert sikeres beváltás esetén `302`-t ad vissza a tényleges
presigned letöltési/megtekintési URL-re, amit a böngésző automatikusan követ.

**Jelszóval védett linknél** a jelszót az `X-Share-Password` HTTP header-ben
kell elküldeni (**nem** query paraméterben — az URL-ek gyakran naplózódnak,
proxy/browser historyban megjelennek, a header nem). Mivel ez egy `GET`
navigáció, ha a UI saját jelszó-bekérő formot mutat a link megnyitása előtt,
a hívást `fetch`-csel kell indítani a header beállításához, majd a kapott
`302 Location` fejlécre kell navigálni (a böngésző natív `fetch` nem követi
automatikusan a redirectet header-rel együtt egy új navigációhoz, ezért ezt
kézzel kell megoldani: `fetch(url, { headers: {...}, redirect: "manual" })`
majd `window.location = response.headers.get("Location")`, vagy egyszerűbben:
csak azoknál a linkeknél kérjen be jelszót előre a UI, amikről *tudja*, hogy
van jelszavuk — ld. lentebb a "nem tudod előre" megjegyzést).

**Fontos biztonsági viselkedés — egységes hibaüzenet:**

| Eset | Válasz |
|---|---|
| A token nem létezik | `404` |
| A token vissza lett vonva | `404` (**ugyanaz**, mint a nem létező) |
| A link lejárt (`expires_at` elmúlt) | `404` (**ugyanaz**) |
| A link jelszóval védett, de nincs/rossz jelszó | `404` (**ugyanaz**) |
| Sikeres beváltás | `302` redirect a fájlra |

Ez **szándékos** biztonsági döntés: a kliens **semmilyen módon nem tudja
megkülönböztetni**, hogy egy adott link miért nem érvényes — ez megakadályozza,
hogy egy támadó információt szerezzen (pl. hogy "létezik egy ilyen token, csak
a jelszó rossz" vs. "ez a token soha nem is létezett"). **A frontendnek egyetlen,
generikus hibaüzenetet kell mutatnia** minden `404` esetén erre a végpontra
(pl. "Ez a link már nem érvényes vagy nem létezik."), **nem szabad** külön
"jelszó szükséges" állapotot feltételezni a válasz alapján.

> **Következmény a UI tervezésre:** mivel a backend nem árulja el előre, hogy
> egy linknek van-e jelszava, a frontend **nem tud** "kérlek add meg a
> jelszót" mezőt megjeleníteni *azelőtt*, hogy megpróbálná a linket jelszó
> nélkül beváltani. Két elfogadható minta:
> 1. A UI mindig mutat egy opcionális jelszó mezőt a link megnyitásakor
>    (a felhasználó tudja, hogy kapott-e jelszót is a linkhez), és ha a
>    jelszó nélküli kísérlet `404`-et ad, a UI felajánlja a jelszó mezőt.
> 2. Ha ez a UX nem elég jó, egy **külön, nem érzékeny** "van-e jelszava a
>    linknek" lekérdezés vezethető be — ez **nincs** implementálva ebben a
>    körben, backend-fejlesztést igényel, ha kell.

**Hozzáférés-számláló:** minden sikeres beváltás növeli a link
`access_count`-ját és frissíti a `last_accessed_at`-et — ez megjelenik a
tulajdonosnak az 5.2 pont listázó végpontján, hasznos jelzésként ("ezt a
linket 12-szer nyitották meg").

---

## 6) Audit napló bővítés

A meglévő `POST /v1/files/audit/log` végpont (`docs/fajlkezeles_frontend_hu.md`
11. pont) mostantól az alábbi új `action` értékeket is naplózza, amikkel a
frontend előzmények-nézetének számolnia kell:

| `action` | Mikor |
|---|---|
| `rename` | fájl átnevezve — `metadata` tartalmazza az új nevet |
| `move` | fájl mozgatva — `metadata.target_folder_id` a cél mappa (vagy hiányzik gyökér esetén) |
| `copy` | fájl lemásolva (ez az **új** másolat audit bejegyzése) — `metadata.source_file_id` a forrás |
| `share_link_create` | nyilvános link létrehozva — `metadata` tartalmazza a `permission`-t és hogy volt-e jelszó |
| `share_link_revoke` | nyilvános link visszavonva |
| `share_link_access` | valaki beváltotta a nyilvános linket — **ez a tulajdonos audit logjában jelenik meg**, mert a beváltó anonim; a `metadata.actor` mindig `"anonymous"` |

---

## 7) Végpontok összefoglaló táblázata

| Végpont | Metódus | Auth hely | Kinek | Cél |
|---|---|---|---|---|
| `/v1/files/rename` | POST | body `Bearer` | tulajdonos/`EDIT` | fájl átnevezése |
| `/v1/files/move` | POST | body `Bearer` | tulajdonos/`EDIT` | fájl mozgatása mappák között |
| `/v1/files/copy` | POST | body `Bearer` | `DOWNLOAD` jogkörrel bárki | fájl másolása |
| `/v1/files/share/link/create` | POST | body `Bearer` | tulajdonos/`SHARE` | nyilvános link létrehozása |
| `/v1/files/share/link/revoke` | POST | body `Bearer` | tulajdonos/`SHARE` | nyilvános link visszavonása |
| `/v1/files/share/link/list` | POST | body `Bearer` | tulajdonos/`SHARE` | aktív linkek listázása |
| `/v1/files/shared/{token}` | GET | **nincs** (opcionális `X-Share-Password` header) | bárki | 302 redirect a fájlra, ha a link érvényes |

---

## 8) Javasolt frontend komponens-felosztás

1. **Kontextusmenü kiegészítése** (fájl-csempe/sor jobbklikk vagy "…" menü):
   "Átnevezés" (inline szerkesztés vagy dialog → `rename`), "Mozgatás"
   (mappa-fa választó dialog, csak az egyező scope-ú mappákat kínálva fel →
   `move`), "Másolás ide…" (ugyanaz a mappa-választó, más célművelettel →
   `copy`).
2. **"Megosztás" panel új "Link" al-fül** (a meglévő egyéni/csoportos
   megosztás fülek mellett): "Új link létrehozása" gomb (permission
   választó, opcionális lejárat dátumválasztó, opcionális jelszó mező) →
   `share/link/create` → a kapott `token`-ből összeállított URL egyszeri
   megjelenítése "Másolás vágólapra" gombbal (**hívja fel a felhasználó
   figyelmét, hogy ezt többé nem tudja újra lekérni**). Lista nézet a már
   létező linkekről (`share/link/list`) `access_count`/`expires_at`
   megjelenítéssel, mindegyik mellett "Visszavonás" gombbal
   (`share/link/revoke`, megerősítő dialógussal).
3. **Publikus link megnyitó oldal** (egy be nem jelentkezett látogató landing
   page-e, ha a link `view` permission-ű és a frontend saját oldalán akarja
   megjeleníteni a tartalmat, nem közvetlen `dl`-redirectet használva):
   jelszó-mező (ha a felhasználó tudja, hogy kapott jelszót), generikus hibaüzenet
   minden `404`-re, sikeres esetben a `302 Location` követése/megjelenítése.
