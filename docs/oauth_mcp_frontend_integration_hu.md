# OAuth 2.1 / MCP integrációs útmutató frontend-fejlesztőknek

Ez a dokumentum azoknak szól, akik a Worf **OAuth 2.1 authorization server + resource
server** rétege ellen írnak kliens- (frontend/mobil/MCP-kliens) kódot. Nem helyettesíti a
`docs/api_endpoints_teljes_hu.md` végpont-referenciát — kifejezetten az OAuth/MCP
folyamatot írja le lépésről lépésre, a hibakezelési szerződéssel és a legutóbbi
(2026-08-28-i) megfelelőségi javításokkal együtt.

A Worf egyszerre:
- **Authorization Server (AS)** — `/oauth/*` végpontok, saját felhasználói fiókok ellen,
- **Resource Server (RS)** — a REST API (`/v1/*`) és az MCP szerver (`/mcp`) a saját maga
  által kiadott tokeneket fogadja el.

Mindkét szerep egyetlen `OAUTH_ISSUER` / `OAUTH_RESOURCE_URI` alá tartozik (alapból
`API_URL`).

---

## 0. Két különálló bejelentkezési útvonal van — először ezt kell eldönteni

A backendben **két, egymástól teljesen független** authentikációs flow fut egymás mellett:

| | Natív login | OAuth 2.1 Authorization Code (+ PKCE) |
|---|---|---|
| Endpoint | `POST /v1/auth/login` (`Auth_Login_Class` → `LoginHandel`) | `GET /oauth/authorize` → `POST /oauth/token` |
| Kinek való | A saját első-fél frontend/mobil kliens | Harmadik fél / MCP kliens (pl. Claude.ai connector), vagy a saját frontend, ha a böngésző-alapú redirect flow-t akarjuk |
| UI | A frontend saját maga rajzolja a login formot, közvetlenül JSON-t küld | A UI-t (login, MFA, consent) **a szerver rendereli** (Jinja sablonok, `app/conf/templates/oauth/*.html`) |
| Válasz | `{"access_token": ..., "refresh_token": ...}` közvetlenül a login response bodyban | `code` a `redirect_uri`-ra, amit utána `/oauth/token`-en kell tokenre váltani |
| Kliens előfeltétel | Nincs — a felhasználó saját email+jelszó fiókjával azonosítja magát | Előre regisztrált `oauth_clients` sor kell (`client_id` + opcionális `client_secret`), lásd 2. fejezet |

**Ha a "frontend" a saját SPA/mobil appot jelenti, és eddig a natív `/v1/auth/login`-t
használta email+jelszóval — azon nem kell semmit módosítani** az OAuth 2.1 miatt, az a
flow változatlan. Az alábbi fejezetek csak akkor relevánsak, ha a frontendnek (vagy egy
külső/MCP kliensnek) az **Authorization Code + PKCE** flow-t kell végigcsinálnia — pl.
delegált hozzáférés kiadásához egy harmadik fél alkalmazásnak (MCP connector), vagy ha a
saját frontend is át akar állni a szabványos böngésző-redirectes bejelentkezésre.

---

## 1. Discovery — honnan tudja a kliens, mit hova küldjön

| Végpont | Mit ad vissza |
|---|---|
| `GET /.well-known/oauth-authorization-server` | RFC 8414: `issuer`, `authorization_endpoint`, `token_endpoint`, `registration_endpoint` (ha DCR engedélyezve), `scopes_supported`, `code_challenge_methods_supported: ["S256"]`, `grant_types_supported`, `token_endpoint_auth_methods_supported` |
| `GET /.well-known/oauth-protected-resource` | RFC 9728: `resource`, `authorization_servers`, `scopes_supported`, `bearer_methods_supported: ["header"]` |
| `GET /.well-known/mcp` | `{"mcpServers": {"worf": {"url": "<issuer>/mcp"}}}` |

**Frontend-teendő:** a kliens induláskor mindig innen olvassa ki az endpointokat és a
támogatott scope-listát — ne hardcode-old az URL-eket, és ne tételezd fel, hogy a
`scopes_supported` lista statikus (a permission-katalógusból generálódik, bővülhet).

---

## 2. Kliens-regisztráció (Dynamic Client Registration, RFC 7591)

```
POST /oauth/register
Content-Type: application/json

{
  "redirect_uris": ["https://your-app.example/callback"],
  "client_name": "My App",
  "token_endpoint_auth_method": "none",   // public kliens (SPA/mobil) -> "none"
  "grant_types": ["authorization_code", "refresh_token"],
  "scope": "openid profile group.post.read offline_access"
}
```

Válasz (201):

```json
{
  "client_id": "<uuid>",
  "client_id_issued_at": 1735689600,
  "token_endpoint_auth_method": "none",
  "grant_types": ["authorization_code", "refresh_token"],
  "response_types": ["code"],
  "redirect_uris": ["https://your-app.example/callback"],
  "client_name": "My App"
}
```

`token_endpoint_auth_method="client_secret_post"` / `"client_secret_basic"` esetén a válasz
tartalmaz egy `client_secret` mezőt is — **ez csak ekkor egyszer jelenik meg**, tárold
biztonságosan (public/SPA/mobil kliens ne kérjen secretet, csak PKCE-t használjon).

A visszakapott `client_id`-t (és ha van, `client_secret`-et) a frontendnek **el kell
tárolnia** a build/deploy configjában — ezt kell használni minden authorize/token
hívásban, **ne hardcode-olj kitalált UUID-t**, mert az az `oauth_clients` táblában nem
fog léteni.

- `redirect_uris`: abszolút URI, fragment nélkül; `https://` bárhol, `http://` csak
  `localhost`/`127.0.0.1`/`::1` loopback hoston.
- Rate limit: 10 kérés / 60 mp / IP.

**⚠️ Élettartam:** ha a regisztráció után a kliens **sosem** jut el a token kiadásig
(soha nem vált be egyetlen authorization code-ot sem), a szerver `OAUTH_DCR_CLIENT_IDLE_TTL_DAYS`
nap után (alapból **14 nap**) automatikusan visszavonja a regisztrációt (védelem a
`/oauth/register` publikus végpont miatti tábla-puffasztás ellen). Ha a klienskonfigod
hosszú ideig inaktív marad használat előtt, számolj ezzel — regisztrálj újra, ha
`invalid_client`-et kapsz egy korábban működő `client_id`-ra.

**📄 CIMD (implementálva, de KIKAPCSOLVA):** a DCR hosszabb távú alternatívája a **CIMD**
(Client ID Metadata Document, `client_id` = a kliens saját maga hostolt metaadat-URL-je) —
a szerveroldali támogatás készen áll, de `OAUTH_CIMD_ENABLED` alapból `false` (tudatos
döntés, nincs rá konkrét kliens-igény) — egy `https://` alakú `client_id` ma elutasításra
kerül. Részletek: [`docs/oauth_cimd_migration_terv_hu.md`](./oauth_cimd_migration_terv_hu.md).

---

## 3. Authorization Code + PKCE flow

A Worf **kizárólag** `response_type=code` + **kötelező PKCE S256**-ot támogat (OAuth 2.1).
A `plain` code_challenge_method el van utasítva.

### 3.1 Lépések

1. A kliens generál egy `code_verifier`-t (43-128 karakter, `[A-Za-z0-9-._~]`) és belőle egy
   `code_challenge = base64url(SHA256(code_verifier))`-t:

   ```js
   // code_verifier: 43-128 karakteres random string [A-Za-z0-9-._~]
   const verifier = base64url(crypto.getRandomValues(new Uint8Array(64)));
   // code_challenge = base64url(SHA256(verifier)), csak S256, "plain" NEM támogatott
   const challenge = base64url(await sha256(verifier));
   sessionStorage.setItem('pkce_verifier', verifier); // kell a token cseréhez
   ```

2. A kliens böngészőt/webview-t nyit erre:

   ```
   GET /oauth/authorize
     ?response_type=code
     &client_id=<client_id>
     &redirect_uri=<redirect_uri>
     &code_challenge=<challenge>
     &code_challenge_method=S256
     &scope=openid profile group.post.read offline_access
     &state=<random_csrf_token>
     &resource=<OAUTH_RESOURCE_URI>   // opcionális, RFC 8707
   ```

   Ez **teljes böngésző-navigáció**, nem `fetch`/XHR: natív/mobil app esetén system
   browser / `ASWebAuthenticationSession` / Custom Tabs megnyitása erre az URL-re; web
   SPA esetén `window.location.href = authorizeUrl` (teljes oldal-redirect, vagy popup +
   `postMessage`).

3. A szerver interaktív HTML lépéseket renderel (`app/conf/templates/oauth/`):
   `login.html` → (ha MFA aktív) `mfa.html` → `consent.html`. Az MFA oldalról vissza lehet lépni a bejelentkezéshez, emailes 2FA-nál új kód is kérhető (`POST /oauth/authorize/resend-mfa`). A saját 2FA a `GET /oauth/security` oldalon állítható be. A login oldalról elérhető a
   regisztráció (`register.html`, ha `OPEN_REGISTER=true`) és az elfelejtett jelszó
   (`forgot-password.html`) is; a jelszó-visszaállító és email-megerősítő levelek linkjei
   szintén OAuth-oldalakra mutatnak (`/oauth/reset-password`, `/oauth/verify-email/{token}`).
   **Ezeket a Worf szerveli —
   a frontendnek NEM kell saját login/consent UI-t építenie**, csak a rendszer böngészőt
   (vagy webview-t) kell erre az URL-re irányítania, és figyelnie a `redirect_uri`-ra
   történő visszatérést. Az állapotot a szerver a `request_id`-vel (Redis) tartja fenn a
   lépések között — **cookie-mentes**, tehát a frontendnek nem kell semmilyen
   session/cookie-kezelést beépítenie ehhez.

4. Jóváhagyás után a szerver átirányít:

   ```
   <redirect_uri>?code=<auth_code>&state=<echo>&iss=<OAUTH_ISSUER>
   ```

   Elutasítás/hiba esetén:

   ```
   <redirect_uri>?error=access_denied&state=<echo>&iss=<OAUTH_ISSUER>
   ```

   **🆕 `iss` paraméter (RFC 9207):** minden redirect — siker ÉS hiba esetén is —
   tartalmazza az `iss` mezőt. **A kliens KÖTELEZŐEN ellenőrizze**, hogy ez pontosan
   egyezik a discovery-ből ismert `issuer`-rel, **mielőtt** a `code`-ot beváltaná vagy a
   `state`-et feldolgozná. Ez védelem "mix-up" támadás ellen olyan környezetben, ahol a
   kliens több authorization servert is kezel (pl. Claude Desktop több MCP connectorral).
   Ha az `iss` hiányzik vagy nem egyezik: a válasz eldobandó, hibát kell mutatni.

5. A kliens ellenőrzi a `state`-et (CSRF), majd beváltja a code-ot a token endpointon (ld.
   4. fejezet).

Ismeretlen `client_id` / nem regisztrált `redirect_uri` esetén nincs hova redirectelni →
a szerver egy generikus **error.html** oldalt mutat a felhasználónak, ezt a frontend nem
kapja el programozottan (ez csak akkor fordulhat elő, ha rossz a config).

### 3.2 `/oauth/authorize` paraméterek

| Paraméter | Kötelező | Megjegyzés |
|---|---|---|
| `response_type` | igen | csak `"code"` |
| `client_id` | igen | a DCR/kézi regisztrációból kapott UUID |
| `redirect_uri` | igen | pontos string-egyezés a regisztrált URI-k egyikével |
| `code_challenge` | igen | S256, 43 karakter, base64url |
| `code_challenge_method` | igen | csak `"S256"` |
| `scope` | nem | space-elválasztott lista; a user tényleges jogaira szűkül loginkor |
| `state` | ajánlott | CSRF-védelem, echo-zva a redirectben |
| `resource` | nem | RFC 8707 — a célszerver kanonikus URI-ja; alapból `OAUTH_RESOURCE_URI` |

---

## 4. Token endpoint

```
POST /oauth/token
Content-Type: application/x-www-form-urlencoded
```

### 4.1 `authorization_code` grant

```
grant_type=authorization_code
&code=<auth_code>
&redirect_uri=<ugyanaz mint az /authorize hívásban>
&code_verifier=<a 3.1/1. lépésben generált verifier>
&client_id=<client_id>            // public kliens
&client_secret=<secret>           // confidential kliens (vagy HTTP Basic header)
&resource=<opcionális>            // ha küldöd, egyeznie KELL az /authorize-kori resource-szal
```

**🆕 `resource` validáció:** ha a token kérés is küld `resource` paramétert, annak
pontosan egyeznie kell azzal, amit az `/oauth/authorize` hívásban (vagy annak hiányában az
alapértelmezett `OAUTH_RESOURCE_URI`-val) küldtél — eltérés esetén `invalid_target` hibát
kapsz. Egyszerű megoldás: vagy sose küldd token-oldalon a `resource`-t, vagy mindig
ugyanazt küldd mindkét helyen.

### 4.2 `refresh_token` grant

```
grant_type=refresh_token
&refresh_token=<refresh_token>
&client_id=...&client_secret=...  // ugyanaz a kliens, aki a tokent kapta
&scope=<opcionális, csak SZŰKÍTÉS>
&resource=<opcionális, csak OAUTH_RESOURCE_URI-val egyezhet>
```

- A `scope` paraméterrel a kért jogkör csak **szűkíthető** az eredetileg engedélyezetthez
  képest, sosem bővíthető — bővítési kísérlet `invalid_scope`-ot ad.
- A refresh token **egyszer használatos és rotálódik**: minden sikeres beváltás új
  `refresh_token`-t ad, a régi azonnal érvénytelenné válik. Ha egy már felhasznált
  (rotált) refresh tokent mutatsz be újra, a szerver ezt visszaélésnek tekinti, és **az
  egész rotációs láncot (minden ebből származó tokent) visszavonja** — ilyenkor a
  felhasználónak újra végig kell mennie a 3. fejezet szerinti flow-n.
- A refresh token **az őt kiadó klienshez van kötve** (`client_id`) — más kliens
  hitelesítő adataival nem váltható be, még akkor sem, ha azok valódiak.

### 4.3 Válasz (mindkét grantnél)

```json
{
  "access_token": "<JWT>",
  "token_type": "Bearer",
  "expires_in": 900,
  "scope": "openid profile group.post.read offline_access",
  "refresh_token": "<opaque token>"
}
```

**🆕 A `refresh_token` mező NEM mindig szerepel a válaszban.** Kizárólag akkor kapsz
refresh tokent, ha a jóváhagyott `scope` tartalmazza az **`offline_access`**-t. Ha a
kliensed hosszan tartó (bejelentkezés nélküli) hozzáférést akar fenntartani, **kötelező**
kérned az `offline_access` scope-ot az `/oauth/authorize` hívásban — enélkül minden
access token lejártakor (alapból 15 perc) a felhasználónak újra be kell jelentkeznie.

Ez viselkedésváltozás a korábbi állapothoz képest (addig minden `authorization_code`
grant automatikusan kapott refresh tokent) — ha a kliensed a válaszban feltétel nélkül
számított a `refresh_token` mezőre, ellenőrizd/frissítsd ezt a logikát.

### 4.4 Kliens-hitelesítés módjai

| Mód | Mikor |
|---|---|
| Nincs (`token_endpoint_auth_method="none"`) | Public kliens (SPA, mobil, CLI) — a PKCE hitelesít. |
| `client_secret_basic` / `client_secret_post` | Confidential kliens (saját backend), secret HTTP Basic headerben vagy form-mezőben (Basic elsőbbséget élvez). |
| `private_key_jwt` (RFC 7523) | Confidential kliens saját aláírt JWT-vel (`client_assertion` + `client_assertion_type=urn:ietf:params:oauth:client-assertion-type:jwt-bearer`), `client_secret` helyett. A publikus JWKS-t regisztrációkor kell megadni. Csak RS256/ES256, max. 5 perces assertion-élettartam, egyszer használatos (`jti` replay-védelem). |

---

## 5. Hibakezelés — teljes referencia

### 5.1 `/oauth/authorize` (böngésző-redirect hibák)

Ha a `client_id`/`redirect_uri` érvénytelen, a szerver **saját hibaoldalt** mutat (nem
redirectel — nem lehet megbízni egy ismeretlen redirect_uri-ban). Minden egyéb hiba a
`redirect_uri`-ra irányít vissza `error`/`error_description`/`state`/**`iss`**
paraméterekkel:

| `error` | Ok |
|---|---|
| `unsupported_response_type` | `response_type` nem `"code"` |
| `unauthorized_client` | a kliens nem használhat `authorization_code` grantet |
| `invalid_request` | hiányzó/hibás PKCE, egyéb kérés-hiba |
| `access_denied` | a felhasználó elutasította a consent képernyőn |

### 5.2 `/oauth/token` (JSON hibák, `{"error": ..., "error_description": ...}`)

| `error` | HTTP | Ok |
|---|---|---|
| `invalid_request` | 400 | hiányzó kötelező paraméter |
| `invalid_client` | **401** + `WWW-Authenticate: Basic realm="oauth"` | ismeretlen kliens / rossz secret / rossz `client_assertion` |
| `invalid_grant` | 400 | érvénytelen/lejárt/felhasznált code vagy refresh token, PKCE-mismatch, redirect_uri-mismatch, kliens-kötés sértése |
| `unsupported_grant_type` | 400 | nem `authorization_code`/`refresh_token` |
| `invalid_scope` | 400 | refresh grantnél az eredetinél szélesebb scope kérése |
| `invalid_target` | 400 | a `resource` paraméter nem egyezik az engedélyezési kérésben rögzítettel (RFC 8707) |

### 5.3 Resource szerver (REST API `/v1/*` és MCP `/mcp`)

| Helyzet | HTTP | `WWW-Authenticate` |
|---|---|---|
| Nincs/érvénytelen/lejárt bearer token | 401 | `Bearer resource_metadata="<API_URL>/.well-known/oauth-protected-resource", scope="<támogatott scope-ok>"` |
| A token érvényes, de a **scope-ja** nem fedi a kért műveletet | **403** | `Bearer error="insufficient_scope", scope="<hiányzó permission>"` |
| A user szerepköre nem jogosult a műveletre (natív, nem-OAuth token) | 403 | — (`{"detail": "Permission denied."}`) |

**Frontend-teendő 403 `insufficient_scope` esetén:** a `WWW-Authenticate` header
`scope` paramétere pontosan megmondja, melyik jogosultság hiányzik a tokenből — ezt vagy
felhasználói üzenetben jelenítsd meg ("ez a művelet szélesebb hozzáférést igényel"), vagy
(step-up authorization még nincs implementálva a szerveren) indíts egy új
`/oauth/authorize` kört, a hiányzó scope-ot is belefoglalva a kérésbe.

---

## 6. Scope-katalógus és least-privilege

Kétféle scope létezik:

- **Pszeudo-scope-ok** (mindig megkaphatók, nem permission-alapúak):
  `openid`, `profile`, `email`, `offline_access`, `read`, `write`.
- **Finomszemcsés permission-scope-ok**: a `permissions` tábla pontozott neveivel
  egyeznek (pl. `group.post.read`, `post.get.global`, `task.read`, …) — ezek a
  `/.well-known/oauth-authorization-server` `scopes_supported` listájából olvashatók ki
  dinamikusan.

Amikor a felhasználó bejelentkezik a consent képernyőn, a kért scope-lista **automatikusan
szűkül** a felhasználó tényleges szerepkör-jogosultságaira — sose kapsz olyan scope-ot a
tokenben, amihez a usernek nincs is joga, még ha kérted is.

### 6.1 MCP toolok és a hozzájuk szükséges scope

A `scope` claim az **MCP tool-hívásoknál is** érvényesítve van (nem csak a REST API-nál):

| MCP tool | Kötelező scope | Megjegyzés |
|---|---|---|
| `list_my_groups` | — | csak a saját tagságok, nincs külön permission |
| `get_group` | — | tagság-ellenőrzés, nincs külön permission |
| `list_group_posts` | `group.post.read` | |
| `list_global_posts` | `post.get.global` | |

Ha ezekhez a scope-okhoz szeretnél MCP-n keresztül hozzáférést adni egy kliensnek,
biztosítsd, hogy az `/oauth/authorize` kérés `scope` paramétere tartalmazza a fenti
neveket.

---

## 7. Refresh token kezelés — gyakorlati összefoglaló

- **Tárold biztonságosan** (SPA-nál lehetőleg ne `localStorage`-ban; natív appnál OS-szintű
  keychain/keystore).
- **Rotáció**: minden refresh után cseréld le a tárolt tokent az újonnan kapottra —
  a régi azonnal érvénytelen.
- **`invalid_grant` refresh közben** → nincs retry-logika, ne próbálkozz automatikusan
  újra ugyanazzal a tokennel; irányítsd a felhasználót vissza a 3. fejezet flow-jára.
- **Csak akkor kapsz refresh tokent**, ha `offline_access` scope-ot kértél (ld. 4.3).

---

## 7.1 Kijelentkezés és saját kliens

**Kijelentkezés:** `POST /oauth/revoke` (RFC 7009), `application/x-www-form-urlencoded`: `token` (a refresh
token; access token is jó), `client_id` (confidential kliensnél a secret is). A teljes munkamenet lezárul.
A válasz `200` akkor is, ha a token ismeretlen vagy már visszavont. Utána a tokeneket a kliens törölje.

**Saját kliens:** a saját frontend és mobilapp `client_id`-ja kerüljön az `OAUTH_FIRST_PARTY_CLIENT_IDS`
környezeti változóba (vesszővel elválasztva). Csak ezek tokenjével érhetők el a `/v1/security/sessions*`,
`/v1/security/backup-codes/*` és `/v1/security/gdpr/export-request` végpontok; más kliens `403`-at kap.

A saját kliensnél nincs hozzájárulási képernyő. A `/oauth/token` `authorization_code` kérése elfogadja a
`device_type`, `device_name`, `safe_device` és `device_token` mezőket: a munkamenet eszközhöz kötődik, a
felhasználó belépési (új eszköznél eszköz-) értesítést kap, és `safe_device=true` mellett az új eszköz a válaszban
megkapja a `device_token`-t.

## 8. Admin: OAuth kliens-kezelés

Új admin végpontok a regisztrált OAuth-kliensek (DCR + kézi) láthatóságához és kézi
visszavonásához — a `/oauth/register` publikus végpont miatti tábla-puffasztás elleni
védelem kiegészítése (az automatikus takarítás mellett, ld. 2. fejezet).

### 8.1 `GET /v1/oauth/admin/clients`

Jogosultság: **`oauth.client.list.admin`** (alapból `root`/`admin` szerepkörnek van).
Natív kliens hitelesítés (Bearer a JSON body `Bearer` mezőjében, a REST API konvenciója
szerint — ld. `docs/api_endpoints_teljes_hu.md` "Body paraméterek" mintáit).

```json
// Request body
{
  "Bearer": "<access_token>",
  "offset": 0,
  "limit": 50,
  "include_revoked": false
}
```

```json
// Response
{
  "items": [
    {
      "client_id": "...",
      "name": "My App",
      "client_type": "public",
      "token_endpoint_auth_method": "none",
      "grant_types": ["authorization_code", "refresh_token"],
      "scopes": [],
      "redirect_uris": ["https://your-app.example/callback"],
      "revoked": false,
      "is_dynamically_registered": true,
      "created_at": "2026-08-28T10:00:00+00:00",
      "client_id_issued_at": 1735689600
    }
  ],
  "total": 1,
  "offset": 0,
  "limit": 50
}
```

### 8.2 `POST /v1/oauth/admin/clients/revoke`

Jogosultság: **`oauth.client.revoke.admin`**. Azonnali hatályú: a klienst ÉS minden hozzá
kiadott élő access/refresh tokent egyszerre visszavon.

```json
// Request
{"Bearer": "<access_token>", "client_id": "<uuid>"}

// Response
{"client_id": "<uuid>", "revoked": true}
```

Ismeretlen `client_id` esetén 404.

### 8.3 CIMD denylist (csak ha `OAUTH_CIMD_ENABLED=true`)

`POST /v1/oauth/admin/cimd-clients/deny` / `.../undeny`, jogosultság
**`oauth.cimd.deny.admin`** — egy CIMD `client_id` URL tiltása/feloldása; tiltáskor a
hozzá kiadott élő tokenek is azonnal visszavonódnak.

---

## 9. Changelog (2026-08-28 megfelelőségi kör)

| Változás | Hatás a kliensre |
|---|---|
| `iss` paraméter minden `/oauth/authorize` redirectben | A kliens validálja a discovery `issuer`-je ellen, mielőtt feldolgozná a választ. |
| `resource` validáció a `/oauth/token`-nél | Ha küldesz `resource`-t, egyezzen az authorize-kori értékkel, különben `invalid_target`. |
| **`offline_access` nélkül nincs `refresh_token`** | Ha hosszú-távú hozzáférés kell, kérd az `offline_access` scope-ot; a válaszban ellenőrizd a mező jelenlétét. |
| Refresh grant scope-szűkítés | `scope` paraméterrel csak szűkíthető a jogkör, nem bővíthető. |
| 403 `insufficient_scope` szabványos `WWW-Authenticate`-tel | REST API-nál és MCP toolhívásoknál egyaránt; a hiányzó scope név a headerben. |
| MCP toolok scope-ellenőrzése | A token `scope` claimje mostantól ténylegesen korlátozza az MCP tool-hívásokat is (ld. 6.1). |
| 401 válasz `scope` hintje (MCP) | A `WWW-Authenticate` header a támogatott scope-listát is tartalmazza. |
| DCR kliens automatikus takarítás | Sosem használt, `OAUTH_DCR_CLIENT_IDLE_TTL_DAYS` (alapból 14) napnál régebbi regisztrációk visszavonódnak. |
| `/v1/oauth/admin/clients` (+ `/revoke`) | Új admin végpontok — ld. 8. fejezet. |
| Refresh token kliens-kötés | A refresh token csak az őt kiadó klienshez váltható be (ld. 4.2). |

---

## Gyors checklist a frontend csapatnak
 
- [ ] Döntsd el a 0. fejezet alapján, tényleg kell-e neked az OAuth flow, vagy elég a
      natív `/v1/auth/login` — ha csak első-fél SPA vagy, és nincs delegált/MCP-igény,
      valószínűleg elég az utóbbi.
- [ ] Regisztrálj klienst a `POST /oauth/register`-en (egyszeri lépés), és a kapott
      `client_id`/`client_secret`-et tedd be a build/deploy configba — **ne hardcode-olj
      kitalált UUID-t**.
- [ ] Generálj `code_verifier`/`code_challenge` (S256) párt minden authorize-indításkor.
- [ ] Az `/oauth/authorize`-ra **teljes böngésző-navigációval** menj, ne `fetch`-csel —
      a login/MFA/consent UI-t a szerver adja.
- [ ] A `redirect_uri`-nak **pontosan** (karakterre) egyeznie kell a DCR-nél megadott
      értékkel — nincs wildcard/prefix-match.
- [ ] A callback route-on ellenőrizd az `iss`-t a discovery `issuer`-je ellen, majd
      olvasd ki a `code`/`state`-et, és váltsd tokenre `POST /oauth/token`-nel a tárolt
      `code_verifier`-rel.
- [ ] Ha hosszú-távú (offline) hozzáférés kell, kérd az `offline_access` scope-ot, és
      ellenőrizd a válaszban a `refresh_token` mező jelenlétét — enélkül nem jön.
- [ ] Kezeld az OAuth hibaformátumot (`{"error", "error_description"}`), ez eltér a
      backend többi endpointjának `{"detail": ...}` formátumától.
- [ ] Refresh-nél mindig a legfrissebb refresh tokent használd; `invalid_grant`/reuse
      esetén essen vissza teljes újra-loginra, ne retry-olj automatikusan.
- [ ] 403 `insufficient_scope` esetén olvasd ki a `WWW-Authenticate` header `scope`
      mezőjét, és vagy jelezd a felhasználónak, vagy indíts új authorize kört bővebb
      scope-pal.
