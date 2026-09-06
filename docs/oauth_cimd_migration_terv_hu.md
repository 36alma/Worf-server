# CIMD (Client ID Metadata Document) migrációs terv

Ez a dokumentum a `docs/oauth_mcp_frontend_integration_hu.md`-ben és a 2026-08-28-i MCP
OAuth 2.1 megfelelőségi jelentésben jelzett nyitott pont kidolgozása: hogyan lehetne a
jelenlegi DCR (RFC 7591) regisztrációt kiváltani/kiegészíteni **Client ID Metadata
Document (CIMD)**-vel, mit nyerünk vele, mit veszítünk, és milyen sorrendben érdemes
bevezetni.

**Állapot (2026-08-28):** az **1–3. fázis teljesen kész** (kód + DB-migráció + teszt) —
a `LoadedClient.db_id` FK-nyitott kérdés is megoldva (`22f60da0c364` migráció). A
végpont-végpontig flow (authorize → consent → token) most már ténylegesen működne egy
CIMD-kliensnek is, **HA** valaki bekapcsolná. **`OAUTH_CIMD_ENABLED` alapból továbbra is
`false`** — ezt a döntést a projekttulajdonossal expliciten egyeztettem (2026-08-28): a
4. fázis (alapértelmezett bekapcsolás) és az 5. fázis (DCR kivezetése) egyaránt **szándékos
nem-döntés** marad, nem hiányzó munka — az indoklás és a döntés a 7. fejezetben.

**⚠️ Nem futtatott migráció:** a `22f60da0c364` Alembic-migrációt írtam, de **nem tudtam
élő adatbázis ellen lefuttatni** ebben a sandboxban (nincs elérhető Postgres). A
`main.py`-beli `run_database_migrations()` a következő alkalmazás-indításkor automatikusan
lefuttatja — de az első éles/staging induláskor érdemes megfigyelni, hogy simán átmegy-e.

---

## 1. Mi az a CIMD, és miért releváns a Worfnak

A **CIMD** (`draft-parecki-oauth-client-id-metadata-document`, OAuth WG munkaanyag) egy
alternatív kliens-azonosítási modell a Dynamic Client Registrationhoz (RFC 7591) képest:

- A `client_id` **maga egy HTTPS URL**, amit a kliens (fejlesztő) hostol — nem egy, az
  authorization server által kiosztott (nálunk UUID) azonosító.
- Amikor az AS egy `/authorize` vagy `/token` kérésben ilyen alakú `client_id`-t lát,
  **lekéri ezt az URL-t** — a válasz egy JSON dokumentum, ugyanolyan mezőkkel, mint a DCR
  regisztrációs válasz (`redirect_uris`, `client_name`, `token_endpoint_auth_method`,
  `grant_types`, `scope`, `jwks`/`jwks_uri`, …).
- **Nincs explicit "regisztrációs" HTTP-hívás** (`POST /oauth/register`) — a kliens csak
  publikálja a dokumentumot a saját domainjén, és ezt az URL-t használja `client_id`-ként.
  Az AS a dokumentumot (cache-elve, TTL-lel) minden alkalommal újra "hitelesnek" tekinti,
  amíg a dokumentum onnan elérhető és érvényes.
- A dokumentumban a `client_id` mezőnek (ha szerepel) **önmagára** kell mutatnia — hasonló
  önigazoló minta, mint amit már használunk a `private_key_jwt`-nél (`iss == sub ==
  client_id`, lásd `services/oauth/client_assertion.py`).

**Miért érdekes ez nekünk konkrétan:** a jelentés #3 pontja (DCR) alapján a `/oauth/register`
egy **publikus, hitelesítés nélküli** végpont — ezt már mitigáltuk (rate limit, admin
lista/revoke, automatikus takarítás — ld. `services/oauth/client_admin.py`,
`services/scheduler.py`), de a **strukturális ok** (bárki regisztrálhat egy `oauth_clients`
sort anélkül, hogy bármit is bizonyítana magáról) megmarad. CIMD-nél a "regisztráció"
maga a domain-birtoklás bizonyítéka (a kliens csak a saját domainjén tud dokumentumot
publikálni) — nincs adatbázis-sor, amit spam-elni lehetne.

---

## 2. Mit nyerünk, mit veszítünk

### Nyereség

| Szempont | DCR (jelenlegi) | CIMD |
|---|---|---|
| Adatbázis-növekedés | Minden regisztráció egy `oauth_clients` sor — takarítás/rate-limit szükséges (most már megvan) | Nincs perzisztens sor a rendes esetben — csak egy rövid TTL-ű cache-bejegyzés |
| "Ki regisztrált?" | Bárki, hitelesítés nélkül | A domain birtoklása implicit bizonyíték — nehezebb tömegesen spamelni |
| Kliens-identitás frissítése | A kliensnek `PUT`/admin-módosítást kellene kérnie (ma nincs update endpoint) | A kliens egyszerűen frissíti a saját hostolt JSON-ját — azonnal (a cache TTL lejártával) érvénybe lép |

### Veszteség / új kockázat

| Szempont | Kockázat |
|---|---|
| **SSRF** | Az AS a `client_id` URL-t (attacker-befolyásolt bemenet) maga kéri le HTTP-n — klasszikus SSRF-felület nyílik a szerveren. **Ez a legkomolyabb új kockázat, alapos védelmet igényel (ld. 4. fejezet).** |
| **Revocation nehezebb** | Nincs `oauth_clients.revoked` sor, amit admin egy kattintással igazra állíthatna (ld. az imént épített `/v1/oauth/admin/clients/revoke`-ot) — egy CIMD-kliens "visszavonása" csak egy külön **denylist**-tel oldható meg (a szerver oldalán tiltjuk le a client_id URL-t, függetlenül attól, mit mond a dokumentum). |
| **Önigazoló metaadat** | A `client_name`/`client_uri`/`logo_uri` mezők a kliens saját állítása — a consent képernyőn ez könnyen phishing-re használható ("Google Drive" névvel, más domainről). A domain (a `client_id` URL origin-je) az egyetlen valódi bizalmi horgony — ezt kell prominensen mutatni, nem a self-asserted nevet. |
| **Cache-frissesség vs. terhelés** | Túl rövid TTL → minden authorize/token kérésnél kimenő HTTP hívás a kliens hostja felé (lassítja a flow-t, DoS-vektor is lehet a kliens hostja ellen ha mi hívjuk túl gyakran). Túl hosszú TTL → egy kompromittált/módosított dokumentum (pl. megváltozott `redirect_uris`) késve érvényesül. |
| **Spec-érettség** | Ez jelenleg **munkaanyag** (draft), nem RFC — a mezőnevek/szemantika még változhatnak. Éles, biztonságkritikus (authentikációs) kódba beépíteni egy nem ratifikált specifikációt kockázatos, amíg nincs rá konkrét kliens-oldali igény (pl. ha Claude.ai/Anthropic hivatalosan megköveteli/preferálja). |

**Következtetés:** a CIMD nem "jobb mindenben" — cserébe hogy megszünteti az adatbázis-
spam kockázatot, egy SSRF-felületet nyit, és gyengíti az admin-oldali kontrollt. A DCR-t a
most megépített lifecycle-védelmekkel (rate limit + admin panel + auto-cleanup)
**rövid távon elégségesnek** tartom; a CIMD-et **feltételes, később bevezetendő**
képességként tervezem, nem azonnali prioritásként.

---

## 3. Architektúra terv — hibrid `client_id` feloldás — ✅ megvalósítva (3. fázis)

A kulcs-belépési pont a `services/oauth/client_validation.py::load_client(client_id)` —
minden OAuth-hívás (`authorize_service.py`, `token_grant.py`, `client_assertion.py`) ezen
keresztül tölti be a klienst. A CIMD ide, egyetlen dispatch-pontba került be, **a hívók
módosítása nélkül**:

```python
# services/oauth/client_validation.py (tényleges implementáció)

def load_client(client_id: str) -> LoadedClient | None:
    from services.oauth import cimd  # lusta import — körkörös import elkerülése
    if cimd.is_cimd_client_id(client_id):
        return cimd.fetch_client_metadata(client_id)  # a flag-ellenőrzés a cimd modulban van
    return _load_registered_client(client_id)  # a mai UUID-alapú DB-lookup, változatlan
```

A `config.OAUTH_CIMD_ENABLED` ellenőrzés magában a `cimd.fetch_client_metadata`-ban van
(nem itt) — így `load_client` mindig egyszerű, feltétel nélküli dispatch, és a modul
egyetlen belépési pontja (`fetch_client_metadata`) felelős a teljes viselkedéséért.

Ezzel a meglévő DCR/kézi kliensek (UUID `client_id`) és a CIMD-kliensek (URL `client_id`)
**ugyanazon a `LoadedClient` szerződésen** keresztül, ugyanazokkal a downstream
ellenőrzésekkel (redirect_uri exact-match, PKCE, scope-normalizálás, `private_key_jwt`)
futnak tovább — a `prepare_authorization_request`, `_authorization_code_grant`,
`_refresh_token_grant` egyáltalán nem módosult ezen a ponton.

### `services/oauth/cimd.py` — ✅ megvalósítva (1. fázis, auditálva a 2. fázisban)

```python
def fetch_client_metadata(client_id_url: str) -> LoadedClient | None:
    if not config.OAUTH_CIMD_ENABLED:
        return None
    if not is_cimd_client_id(client_id_url):
        return None
    if store.cimd_is_denied(client_id_url):
        return None
    cached = store.cimd_get_cached(client_id_url)
    if cached is not None:
        return _loaded_client_from_dict(cached)  # sérült cache -> csendes cache-miss
    doc = _safe_fetch_json(client_id_url)          # ld. 4. fejezet — SSRF védelem
    client = _validate_document(doc, client_id_url) if doc else None
    if client is None:
        return None
    store.cimd_cache_put(client_id_url, _loaded_client_to_dict(client), ...)
    return client
```

- **Cache**: Redis (`services/oauth/store.py`), kulcs: `oauth:cimd_doc:<sha256(client_id_url)>`.
- **Denylist**: `oauth:cimd_denied:<sha256(client_id_url)>` — admin API-val írható (ld. 5. fejezet), a `fetch_client_metadata` MINDIG ezt nézi meg elsőként.
- `_validate_document`: a DCR (`dcr.py`) meglévő validátorait hasznosítja újra — ugyanaz a mezőszerkezet. Plusz önigazolás-ellenőrzés: ha a dokumentum tartalmaz `client_id` mezőt, annak pontosan egyeznie kell a lekért URL-lel (mix-up védelem).

### ✅ `LoadedClient.db_id` FK-probléma — megoldva (`22f60da0c364` migráció)

Egy CIMD-kliensnek nincs `oauth_clients` DB sora, ezért `cimd.py` egy determinisztikus,
`client_id_url`-ból származtatott **szintetikus** UUID-t generál (`_synthetic_db_id`,
`uuid5(NAMESPACE_URL, url)`) a `LoadedClient.db_id` mezőhöz. Ez eleve megfelelt az
`oauth_refresh_tokens.client_id` oszlopnak (nem FK-kényszerített, sima UUID oszlop) —
az `oauth_access_tokens.client_id` valódi `ForeignKey("oauth_clients.id")` kényszerét
viszont a **"Séma-lazítás" út** (az eredetileg tervezett #1 opció) oldja fel:

- `22f60da0c364` migráció: `oauth_access_tokens.client_id` NOT NULL → nullable, plusz egy
  új, FK NÉLKÜLI `cimd_client_id TEXT NULL` oszlop, egy CHECK constraint-tel
  (`(client_id IS NOT NULL) != (cimd_client_id IS NOT NULL)` — pontosan az egyik legyen
  kitöltve).
- `models/auth/oauth_access_tokens_model.py`: a fenti tükrözve (`client_id: Optional`,
  új `cimd_client_id: Optional[str]` mező, `client` reláció `Optional`-lá téve).
- `services/auth/token/access/accesscreate.py` (`AccessTokenCreate` — ÁLTALÁNOS, nem
  csak OAuth-célú helper, natív login/refresh flow-k is hívják): `db_client_id: UUID |
  None` + új `cimd_client_id: str | None` paraméter, futásidejű védelemmel (pontosan az
  egyik legyen kitöltve — `AppError`, mielőtt a DB CHECK constraint egyáltalán
  lefutna). A 3 valódi hívó (natív login/refresh, OAuth `issue.py`) mindegyike ma is
  mindig valódi UUID-t ad át — a szignatúra-bővítés 100% visszafelé kompatibilis.
- `services/oauth/issue.py`: `is_cimd_client_id(client.client_id)` alapján dönti el,
  melyik paramétert tölti ki.
- `services/oauth/cimd.py::deny()`: denylistre tételkor a már kiadott access ÉS refresh
  tokeneket is kaszkádoló módon visszavonja (`_revoke_issued_tokens`) — ugyanaz a minta,
  mint a DCR-kliens admin-revoke-nál.

Ezzel **a hibrid dispatch, a CIMD fetch-logika ÉS a teljes end-to-end flow (authorize →
consent → token) is működne**, ha `OAUTH_CIMD_ENABLED=true` lenne — a korábban ide beépített,
authorize-időbeli explicit elutasítást (ami a megoldatlan FK miatt kellett) el is
távolítottam, mivel feleslegessé vált.

**⚠️ A migrációt nem tudtam élő DB ellen lefuttatni** (nincs Postgres ebben a sandboxban)
— ld. a dokumentum tetején lévő állapot-jegyzetet.

---

## 4. SSRF-védelem — a kritikus rész

Mivel a szerver a `client_id`-ből (közvetve kliens/attacker-befolyásolt bemenet) épít
kimenő HTTP-kérést, ez **kötelezően** az alábbi védelmi rétegeket igényli, mielőtt
egyáltalán engedélyezhető lenne éles környezetben:

1. **Séma-korlátozás**: kizárólag `https://`, semmi más (`http`, `file`, `gopher`, stb.).
2. **DNS-feloldás utáni IP-ellenőrzés**: a hostnév feloldása UTÁN, a tényleges kapcsolódás
   ELŐTT ellenőrizni kell, hogy a feloldott IP **nem** esik privát/loopback/link-local/
   multicast/reserved tartományba (RFC 1918, `127.0.0.0/8`, `169.254.0.0/16`,
   `::1`, `fc00::/7`, stb.) — ez védi a belső infrastruktúrát (adatbázis, Redis, belső
   admin API-k) a "kliens saját magára mutat" trükktől.
3. **DNS rebinding védelem**: a fenti ellenőrzés és a tényleges kapcsolódás között a
   host TCP-kapcsolatot **a már ellenőrzött IP-re** kell nyitni (ne engedjünk egy második,
   független DNS-feloldást a HTTP-kliensben — pl. `requests`/`httpx` esetén egyedi
   `transport`/`resolver` vagy explicit IP-re kötött kapcsolat szükséges).
4. **Redirect-tiltás vagy szigorú korlátozás**: alapból ne kövessünk HTTP redirectet; ha
   mégis (pl. egy hop erejéig), az új célra is végig kell futtatni az 1–3. lépést.
5. **Timeout**: rövid (pl. 3 mp) kapcsolódási és olvasási timeout — védelem lassú
   válaszokkal való erőforrás-kimerítés (DoS) ellen.
6. **Válaszméret-korlát**: pl. max. 64 KB — egy JSON metaadat-dokumentum ennél sosem
   nagyobb, ez védelem a memória-kimerítés ellen.
7. **Content-Type ellenőrzés**: csak `application/json` (vagy azzal kompatibilis)
   válasz fogadható el.
8. **Kimenő kérés hitelesítő adat nélkül**: a fetch soha ne vigyen magával semmilyen
   belső hitelesítő adatot (cookie, Authorization header) — ez egy tisztán kifelé irányuló,
   anonim GET.
9. **Rate limit a fetch-mechanizmusra magára is**: ne csak a `/oauth/authorize`
   végpontra vonatkozzon a meglévő IP-alapú rate limit, hanem a cache-mögötti fetch
   gyakoriságára is (pl. ugyanarra a `client_id`-ra percenként legfeljebb egyszer
   fetchelünk, a cache TTL-jén belül biztosan nem).

**Ajánlás:** ezt a fetch-modult **külön biztonsági review-nak kell alávetni**, mielőtt
bármilyen éles forgalmat enged át rajta — ez nem egy szokásos feature-review, hanem
kifejezetten SSRF-fókuszú audit (pl. `security-review` skill futtatása rajta, vagy külső
pentest).

### 4b. Elvégzett önaudit és találatok (2. fázis, 2026-08-28)

A fenti 1–9. pontok mindegyike implementálva van `services/oauth/cimd.py`-ban. Az önaudit
során (empirikus teszteléssel, nem csak feltételezéssel) az alábbi konkrét hibákat találtuk
és javítottuk:

| # | Találat | Súlyosság | Javítás |
|---|---|---|---|
| 1 | `urlsplit(url).port` **kivételt dob** (`ValueError`) hibás/tartományon-kívüli port-stringre (pl. `https://host:abc/doc.json`) — egy ilyen `client_id` az egész `/oauth/authorize` kérést crashelte volna | Funkcionális (DoS-szerű, nem SSRF) | `_parts_use_allowed_port()` try/except-tel, csendes elutasítás |
| 2 | Lassú-trickle DoS: a per-hívás socket-timeout nem korlátozza a TELJES fetch (connect+handshake+request+read) wall-clock idejét — egy szerver, ami a timeout-nál rövidebb időközönként küld egy-egy bájtot, a végtelenségig elhúzhatta volna | Közepes (elérhetőség) | Abszolút (monotonic clock) deadline, minden fázis előtt újraszámolt socket-timeout-tal (`_remaining()`) |
| 3 | Content-Type ellenőrzés substring-alapú volt (`"application/json" in content_type`) — egy `"text/html; x=application/json"` tévesen átment volna | Alacsony | Pontos média-típus egyezés (`;` előtti rész, trim, lowercase) |
| 4 | Sérült/váratlan-alakú Redis cache-bejegyzés `_loaded_client_from_dict`-ben crashelt volna (`KeyError`) | Alacsony (csak Redis-kompromittálódás vagy jövőbeli séma-refaktor esetén releváns) | try/except, cache-missként kezelve, friss fetch-csel folytatva |

Expliciten tesztelt, de **nem bizonyult kihasználhatónak** (dokumentálva a modul
docstringjében is): (a) IPv4-mapped IPv6 loopback-bypass (`::ffff:127.0.0.1`) — a Python
`ipaddress` modulja ezt már helyesen `is_loopback=True`-ként kezeli; (b) CRLF-injekció a
hostname/path mezőkön keresztül — a `urllib.parse.urlsplit` a vezérlő karaktereket
eltávolítja feldolgozás előtt; (c) decimális/oktális/hex IPv4-literál trükkök — a
validáció a DNS-feloldás UTÁNI IP-n történik, nem a hostname-stringen.

Ez egy **alapos önaudit volt, nem független külső pentest**. Éles (akár csak
dev/staging) bekapcsolás előtt továbbra is ajánlott egy független biztonsági szempár —
ez a találati táblázat jó kiindulópont, de nem helyettesíti.

---

## 5. Admin-oldali kontroll (denylist) — ✅ megvalósítva (3. fázis)

Mivel CIMD-kliensnél nincs `oauth_clients` sor, a `/v1/oauth/admin/clients` (+ `/revoke`)
**nem látja/nem tudja visszavonni** őket — ehhez egy párhuzamos denylist-mechanizmus
készült:

- `POST /v1/oauth/admin/cimd-clients/deny` — `{"Bearer": ..., "client_id_url": "https://evil.example/oauth-client.json"}` → felkerül a denylistre (Redis, tartós — nincs TTL), a cache-ben lévő bejegyzés azonnal törlődik. Preventív tiltás is lehetséges (a client_id-nek nem kellett korábban sikeresen lekérve lennie).
- `POST /v1/oauth/admin/cimd-clients/undeny` — levétel a denylistről.
- Új, dedikált jogosultság: `oauth.cimd.deny.admin` (alapból `root`/`admin` szerepkörnek van), mivel funkcionálisan más művelet, mint a DCR-kliens visszavonás.
- **Megfigyelhetőség (NEM készült el)**: a "kik használják a rendszert CIMD-kliensként"
  kérdés (egy "utoljára látva" bejegyzés minden sikeres `fetch_client_metadata` hívásnál)
  továbbra sincs implementálva — csak akkor van értelme, ha a hibrid dispatch ténylegesen
  forgalmat kap (ld. 7. fejezet, jelenleg `OAUTH_CIMD_ENABLED=false`).

`services/oauth/client_validation.py::load_client` mostantól ténylegesen dispatch-el:
`https://` alakú `client_id` → `cimd.fetch_client_metadata`, minden más → a meglévő
UUID-alapú DB-lookup (átnevezve `_load_registered_client`-re). Ez a **hibrid feloldás**,
amit a 3. fejezet tervezett — a hívók (`authorize_service.py`, `token_grant.py`,
`client_assertion.py`) egyáltalán nem változtak.

**⚠️ Fontos korlátozás:** amíg `OAUTH_CIMD_ENABLED=false` (alapértelmezett), a dispatch
gyakorlatilag holt ág — `cimd.fetch_client_metadata` a flag-ellenőrzésen mindig elbukik,
tehát egy `https://` `client_id` továbbra is `None`-t ad (ugyanazt, mint korábban, amikor
egyszerűen elbukott volna az UUID-parse-on). **Élő viselkedésváltozás csak akkor történik,
ha valaki expliciten bekapcsolja a flaget** — ld. 7. fejezet.

---

## 6. Consent-képernyő hatása — ✅ megvalósítva (3. fázis)

A `consent.html` a DB-ben tárolt `client.name` mezőt mutatja — CIMD-nél ez a mező a
kliens **önigazoló** állítása, nem erősebb bizalmi jel, mint maga a domain. Megvalósítva:

- `_ConsentCtx`-hez (`authorize_route.py`) új `client_origin: str = ""` mező — a
  `client_id` URL host-ja, kizárólag CIMD-kliensnél töltődik ki
  (`cimd.is_cimd_client_id` ellenőrzéssel).
- `consent.html`: ha `client_origin` jelen van, ez jelenik meg **prominensen**
  (a client-name helyén), a self-asserted `client_name` pedig másodlagos, expliciten
  "saját állítása szerint" jelölésű szövegként — pl. `docs.example.com` (nagy, elsődleges)
  / `saját állítása szerint: "Weboldalam" — hozzáférést kér a fiókodhoz` (másodlagos).
- DCR/kézi (UUID `client_id`) kliens esetén `client_origin` üres marad, a mai viselkedés
  változatlan.

---

## 7. Roadmap — javasolt bevezetési sorrend

| Fázis | Tartalom | Kapu (mikor lép tovább) | Állapot |
|---|---|---|---|
| **0** | DCR + rate limit + admin lista/revoke + auto-cleanup (`OAUTH_DCR_CLIENT_IDLE_TTL_DAYS`) | — | ✅ Kész |
| **1 — izolált fetch-modul** | `services/oauth/cimd.py` **feature-flag mögött** (`OAUTH_CIMD_ENABLED=false` alapból), SSRF-védelemmel, Redis cache + admin denylist | A modul önmagában, izoláltan tesztelhető legyen | ✅ **Kész** |
| **2 — biztonsági audit** | Alapos önaudit (empirikus teszteléssel) — 4 konkrét hiba találva és javítva (ld. 4b. fejezet: port-parse crash, lassú-trickle DoS, Content-Type substring-rés, sérült cache-crash) | Független külső review/pentest éles bekapcsolás előtt továbbra is ajánlott | ✅ **Önaudit kész** (2026-08-28) — ⚠️ független audit még nem történt |
| **3 — hibrid dispatch + denylist admin API + FK-megoldás** | `client_validation.load_client` kiegészítve, `/v1/oauth/admin/cimd-clients/{deny,undeny}` végpontok, consent-képernyő `client_origin`, `22f60da0c364` DB-migráció (`oauth_access_tokens.client_id` nullable + `cimd_client_id` oszlop), `AccessTokenCreate`/`issue.py` frissítve, kaszkádoló token-visszavonás denylistelésnél | — | ✅ **Teljesen kész** (2026-08-28) |
| **4 — opt-in éles bevezetés** | `OAUTH_CIMD_ENABLED=true` élesben | Konkrét kliens-oldali igény + a draft spec érettsége + független (nem önaudit) biztonsági review | ⬜ **Tudatos nem-döntés** — a projekttulajdonossal egyeztetve (2026-08-28): marad opt-in, env var mögött; az alapérték NEM változik `true`-ra |
| **5 (opcionális, hosszú táv)** | DCR fokozatos visszaszorítása / csak legacy-kompatibilitás | Csak ha a CIMD széles körben elterjed az MCP-ökoszisztémában | ⬜ **Tudatos nem-döntés** — a projekttulajdonossal egyeztetve (2026-08-28): nem végezzük el, a DCR marad az elsődleges regisztrációs mód |

### A 4. és 5. fázisról hozott döntés (2026-08-28)

Miután a 3. fázis (a technikai előfeltétel — FK-probléma) elkészült, expliciten
rákérdeztem a projekttulajdonosnál a 4. és 5. fázis bevezetésére, mert mindkettő olyan
kockázatot hordoz, amit kód-szinten nem lehet/szabad egyoldalúan eldönteni:

- **4. fázis** a `OAUTH_CIMD_ENABLED` alapértékének `true`-ra állítását jelentette volna —
  ez élesben (és minden dev/staging-en) alapból aktív SSRF-felületet nyitna, amit eddig
  csak **önaudit** (nem független biztonsági szakértő) nézett át, és aminek jelenleg
  **nulla valós kliense** van.
- **5. fázis** a DCR (`/oauth/register`) kivezetését jelentette volna — ez **eltörné a
  már regisztrált, élő OAuth-klienseket**, egy olyan alternatíva javára, aminek nulla
  felhasználója van.

A válasz mindkettőre: **maradjon a biztonságosabb alapértelmezés** — a `OAUTH_CIMD_ENABLED`
env var-ral bármikor, kódmódosítás nélkül bekapcsolható, ha valaha konkrét igény lesz rá;
a DCR marad az elsődleges, támogatott regisztrációs mód.

**Összefoglalva:** a CIMD ma egy teljesen inaktív (`OAUTH_CIMD_ENABLED=false`), auditált,
tesztelt, **és VÉGPONTTÓL VÉGPONTIG működőképes** (ha bekapcsolnák) képesség — biztonságosan
a helyén van, amíg nem lesz rá konkrét igény. Ha ez változik, a bekapcsolás mostantól
tisztán env var-kérdés — nincs több technikai előfeltétel.
