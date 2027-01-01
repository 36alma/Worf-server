"""CIMD (Client ID Metadata Document, draft-parecki-oauth-client-id-metadata-document)
— feature-flag mögötti (`config.OAUTH_CIMD_ENABLED`, alapból KIKAPCSOLVA) modul.

Állapot (docs/oauth_cimd_migration_terv_hu.md): 1-3. fázis kész. A
`client_validation.load_client()` ezt a modult hívja `https://` alakú `client_id`-nál
(hibrid dispatch) — amíg `OAUTH_CIMD_ENABLED=false` (alapértelmezett), ez az egész ág
gyakorlatilag holt kód (`fetch_client_metadata` a flag-ellenőrzésen mindig elbukik).

A CIMD lényege: a `client_id` maga egy https URL, amit a kliens hostol; a tartalma egy
RFC 7591-hez hasonló JSON metaadat-dokumentum. Mivel a szerver ide kimenő HTTP-kérést
indít kliens/attacker-befolyásolt címre, ez klasszikus SSRF-felület — a védelmi rétegek:

- csak `https`, csak a 443-as port (hibás/túlcsorduló port-string -> elutasítás, nem kivétel),
- DNS-feloldás UTÁN, kapcsolódás ELŐTT minden feloldott cím publikus-e ellenőrzés
  (privát/loopback/link-local/multicast/reserved/unspecified tartományok kizárva — az
  `ipaddress` modul az IPv4-mapped IPv6 címeket (`::ffff:127.0.0.1` stb.) is helyesen
  felismeri, ellenőrizve),
- a TCP-kapcsolat a check idején rögzített (pinned) IP-re megy — a TLS SNI/Host viszont
  az eredeti hostname marad (helyes tanúsítvány-ellenőrzéshez) — ez védelem DNS-rebinding
  (time-of-check/time-of-use DNS-csere) ellen,
- nincs redirect-követés (nem 200-as válasz = elutasítás),
- ABSZOLÚT (wall-clock) timeout a teljes fetch-re (connect+handshake+request+read), nem
  csak egyenkénti socket-timeout — védelem a "lassú trickle" DoS ellen, ahol a szerver
  a timeout-nál rövidebb időközönként küld egy-egy bájtot a végtelenségig,
- válaszméret-korlát,
- `Content-Type: application/json` kikényszerítve (pontos média-típus egyezés, nem
  substring-keresés),
- admin denylist, amit a fetch minden cache-nél/hívásnál előbb ellenőriz,
- a Redis cache-ből visszaolvasott (deszerializált) adat hibája sosem crashel — cache-miss-
  ként kezelve friss fetch-csel folytatódik.

Az alábbi, korábban felmerült gyanús pontokat expliciten teszteltük és NEM bizonyultak
kihasználhatónak, ezért nincs rájuk külön védelem: (a) CRLF-injekció a hostname/path
mezőkön keresztül — a `urllib.parse.urlsplit` a `\t`/`\r`/`\n` karaktereket eltávolítja a
bemenetből még feldolgozás előtt; (b) decimális/oktális/hex IPv4-literál trükkök
(`http://2130706433/`) — mivel a validáció a DNS-FELOLDÁS UTÁNI IP-n történik, nem a
hostname-stringen, a feloldott cím (bármilyen szintaxisból is jött) ugyanúgy átmegy a
publikusság-ellenőrzésen.

**`LoadedClient.db_id` — megoldva (3. fázis, 22f60da0c364 migráció).** Egy CIMD-kliensnek
nincs `oauth_clients` sora, ezért a `db_id` egy determinisztikus, `client_id_url`-ból
származtatott szintetikus UUID (`_synthetic_db_id`, `uuid5(NAMESPACE_URL, url)`).
`oauth_refresh_tokens.client_id`-nak ez eleve megfelelt (nincs FK azon az oszlopon).
`oauth_access_tokens.client_id`-hoz a 22f60da0c364 migráció nullable-re lazította a
korábbi NOT NULL FK-t, és felvett egy FK nélküli `cimd_client_id` (a client_id URL)
oszlopot — `services/oauth/issue.py` a kettő közül a megfelelőt tölti ki
(`AccessTokenCreate(db_client_id=..., cimd_client_id=...)`), sose mindkettőt.
"""
from __future__ import annotations

from services.audit import writer as audit
from services.audit.actions import AuditAction
import http.client
import ipaddress
import json
import socket
import ssl
import time
from typing import cast
from urllib.parse import SplitResult, urlsplit
from uuid import NAMESPACE_URL, UUID, uuid5

from core import config, logger
from db.session import SessionLocal
from models import oauth_access_tokens_model, oauth_refresh_tokens_model
from services.oauth import store
from services.oauth.client_validation import LoadedClient
# A DCR (RFC 7591) validátorai újrafelhasználva — ugyanaz a metaadat-mezőszerkezet
# (redirect_uris/token_endpoint_auth_method/grant_types/scope/jwks). Ez tudatos
# modulközi csatolás egy "private" (aláhúzás-prefixű) API-ra — ld. docs/oauth_cimd_migration_terv_hu.md.
from services.oauth.dcr import (
    _validate_auth_method,  # pyright: ignore[reportPrivateUsage]
    _validate_grant_types,  # pyright: ignore[reportPrivateUsage]
    _validate_jwks,  # pyright: ignore[reportPrivateUsage]
    _validate_redirect_uris,  # pyright: ignore[reportPrivateUsage]
    _validate_scopes,  # pyright: ignore[reportPrivateUsage]
)
from services.oauth.oauth_errors import OAuthError

_ALLOWED_SCHEME = "https"
_ALLOWED_PORT = 443
_PRIVATE_KEY_JWT = "private_key_jwt"


# --- client_id shape detection -------------------------------------------------------

def is_cimd_client_id(client_id: str) -> bool:
    """Csak https URL-t fogadunk el CIMD client_id-ként — a DCR/kézi UUID-k sosem
    illeszkednek erre (a `client_validation.load_client` UUID-parse-a elbukna rajta),
    tehát a két ág diszjunkt, nincs ütközés."""
    parts = urlsplit(client_id)
    return parts.scheme == _ALLOWED_SCHEME and bool(parts.hostname)


# --- SSRF-safe fetch -------------------------------------------------------------------

def _is_public_ip(ip_str: str) -> bool:
    ip = ipaddress.ip_address(ip_str)
    return not (
        ip.is_private or ip.is_loopback or ip.is_link_local
        or ip.is_multicast or ip.is_reserved or ip.is_unspecified
    )


def _resolve_public_ip(hostname: str, port: int) -> str | None:
    """DNS-feloldás + MINDEN visszaadott cím ellenőrzése — ha akár egyetlen feloldott
    cím sem publikus, az egész hostot elutasítjuk (védelem a többcímes DNS-trükkök
    ellen: pl. egy A-rekord, ami publikus ÉS belső címet is visszaad)."""
    try:
        infos = socket.getaddrinfo(hostname, port, proto=socket.IPPROTO_TCP,
                                   type=socket.SOCK_STREAM)
    except socket.gaierror as e:
        logger.debug(False, {"error_type": type(e).__name__}, "CIMD hosztnév feloldása sikertelen.")
        return None
    ips: set[str] = set()
    for info in infos:
        candidate = info[4][0]
        if isinstance(candidate, str):
            ips.add(candidate)
    if not ips:
        return None
    for ip in ips:
        if not _is_public_ip(ip):
            return None
    return next(iter(ips))


def _remaining(deadline: float) -> float:
    """A determinisztikus alsó korlát (1 ms) miatt sosem adunk át 0/negatív timeout-ot
    a socket rétegnek (ami "blocking" módra váltana, ahelyett hogy azonnal időtúllépést
    jelezne) — ha a determinisztikus határidő már lejárt, az 1 ms gyakorlatilag azonnal
    timeoutol a következő blokkoló hívásnál."""
    return max(deadline - time.monotonic(), 0.001)


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    """A TCP-kapcsolat a `_resolve_public_ip`-ben MÁR ellenőrzött (pinned) IP-re megy —
    a TLS SNI és a tanúsítvány-ellenőrzés viszont az eredeti hostname-en marad. Enélkül
    egy második, önálló DNS-feloldás (amit maga a socket/SSL réteg végezne) DNS-rebinding
    ablakot nyitna a check és a tényleges kapcsolódás között.

    SECURITY: a `deadline` egy ABSZOLÚT (monotonic clock) időpont, nem egy relatív
    socket-timeout — `connect()` ez alapján számol MARADÉK időt, és a hívó
    (`_safe_fetch_json`) a request/response fázis előtt is újraszűkíti a socket
    timeout-ját ugyanerre a deadline-ra. Enélkül egy szerver, ami a socket-timeout-nál
    rövidebb időközönként küld egy-egy bájtot, a végtelenségig elhúzhatná a fetch-et."""

    def __init__(self, hostname: str, pinned_ip: str, port: int, deadline: float) -> None:
        ssl_context = ssl.create_default_context()
        super().__init__(hostname, port, timeout=_remaining(deadline), context=ssl_context)
        self._pinned_ip = pinned_ip
        self._ssl_context = ssl_context
        self._deadline = deadline

    def connect(self) -> None:
        sock = socket.create_connection((self._pinned_ip, self.port), timeout=_remaining(self._deadline))
        sock.settimeout(_remaining(self._deadline))
        self.sock = self._ssl_context.wrap_socket(sock, server_hostname=self.host)
        self.sock.settimeout(_remaining(self._deadline))


def _request_path(parts: SplitResult) -> str:
    path = parts.path or "/"
    return f"{path}?{parts.query}" if parts.query else path


def _read_response_body(resp: http.client.HTTPResponse, max_bytes: int) -> bytes | None:
    """Státusz/Content-Type/méret ellenőrzés — `None`, ha bármelyik elutasító.
    SECURITY: nincs redirect-követés, bármi, ami nem 200, elutasítás. A Content-Type a
    média-típusra PONTOSAN illeszkedik (a paramétereket, pl. `; charset=`, levágva) —
    nem substring-keresés, hogy egy "text/html;x=application/json" ne csússzon át."""
    if resp.status != 200:
        return None
    content_type = resp.getheader("Content-Type", "")
    media_type = content_type.split(";", 1)[0].strip().lower()
    if media_type != "application/json":
        return None
    body = resp.read(max_bytes + 1)
    if len(body) > max_bytes:
        return None
    return body


def _parse_json_document(body: bytes) -> dict[str, object] | None:
    try:
        doc = json.loads(body.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        logger.debug(False, {"error_type": type(e).__name__}, "CIMD dokumentum nem érvényes JSON.")
        return None
    if not isinstance(doc, dict):
        return None
    return cast("dict[str, object]", doc)


def _parts_use_allowed_port(parts: SplitResult) -> bool:
    """`SplitResult.port` `ValueError`-t dob hibás/tartományon-kívüli port-stringre
    (pl. `https://host:abc/doc.json` vagy egy 65535-nél nagyobb szám) — ezt itt
    csendes elutasításra fordítjuk, hogy a hívó sose kapjon váratlan kivételt egy
    attacker-befolyásolt `client_id` URL-től."""
    try:
        return parts.port in (None, _ALLOWED_PORT)
    except ValueError as e:
        logger.debug(False, {"error_type": type(e).__name__}, "CIMD client_id URL portja érvénytelen.")
        return False


def _safe_fetch_json(url: str) -> dict[str, object] | None:
    parts = urlsplit(url)
    if parts.scheme != _ALLOWED_SCHEME or not parts.hostname:
        return None
    if not _parts_use_allowed_port(parts):
        return None

    pinned_ip = _resolve_public_ip(parts.hostname, _ALLOWED_PORT)
    if pinned_ip is None:
        return None

    deadline = time.monotonic() + float(config.OAUTH_CIMD_FETCH_TIMEOUT_SECONDS)
    max_bytes = config.OAUTH_CIMD_MAX_DOCUMENT_BYTES
    conn = _PinnedHTTPSConnection(parts.hostname, pinned_ip, _ALLOWED_PORT, deadline)
    try:
        conn.request("GET", _request_path(parts), headers={
            "Host": parts.hostname,
            "Accept": "application/json",
            "User-Agent": "Worf-OAuth-CIMD-Fetcher/1.0",
            "Connection": "close",
        })
        # A determinisztikus (abszolút) timeoutot a request/response fázis előtt is
        # újraszűkítjük — enélkül a socket a connect()-kori teljes timeoutot kapná
        # vissza minden egyes blokkoló hívásnál (lassú-trickle DoS, ld. osztály docstring).
        if conn.sock is not None:
            conn.sock.settimeout(_remaining(deadline))
        body = _read_response_body(conn.getresponse(), max_bytes)
    except (OSError, ssl.SSLError, http.client.HTTPException) as e:
        logger.debug(False, {"error_type": type(e).__name__}, "CIMD dokumentum lekérése sikertelen.")
        return None
    finally:
        conn.close()

    return _parse_json_document(body) if body is not None else None


# --- document validation ---------------------------------------------------------------

def _synthetic_db_id(client_id_url: str) -> UUID:
    """Determinisztikus, a client_id URL-ből származtatott UUID — ld. a modul docstring
    'Nyitott kérdés' szakaszát: ez NEM valódi DB foreign key."""
    return uuid5(NAMESPACE_URL, client_id_url)


def _validate_document(doc: dict[str, object], client_id_url: str) -> LoadedClient | None:
    # Önigazolás: ha a dokumentum tartalmaz client_id mezőt, az PONTOSAN a lekért URL
    # kell legyen — különben egy másik kliens dokumentumát fogadnánk el idegen URL alatt
    # (mix-up jellegű kockázat).
    declared_client_id = doc.get("client_id")
    if declared_client_id is not None and declared_client_id != client_id_url:
        return None

    try:
        redirect_uris = _validate_redirect_uris(doc.get("redirect_uris"))
        auth_method = _validate_auth_method(doc.get("token_endpoint_auth_method"))
        grant_types = _validate_grant_types(doc.get("grant_types"))
        scopes = _validate_scopes(doc.get("scope"))
        jwks = _validate_jwks(doc.get("jwks")) if auth_method == _PRIVATE_KEY_JWT else None
    except OAuthError as e:
        logger.debug(False, {"error_type": type(e).__name__}, "CIMD metaadat-validáció sikertelen.")
        return None

    name_raw = doc.get("client_name")
    name = name_raw if isinstance(name_raw, str) and name_raw.strip() else client_id_url

    return LoadedClient(
        db_id=_synthetic_db_id(client_id_url),
        client_id=client_id_url,
        name=name,
        # CIMD kliensnek nincs regisztrációs csatornája, ahol titkot cserélhetnénk —
        # csak "none" (PKCE-only public) vagy "private_key_jwt" lehet érvényes; a
        # _validate_auth_method bármit enged, amit a DCR is, de secret_hash itt sosem
        # állítható be (nincs honnan).
        secret_hash=None,
        redirect_uris=redirect_uris,
        grant_types=grant_types,
        scopes=scopes,
        token_endpoint_auth_method=auth_method,
        is_public=(auth_method == "none"),
        jwks=jwks,
    )


# --- (de)serialization a Redis cache-hez ------------------------------------------------

def _loaded_client_to_dict(client: LoadedClient) -> dict[str, object]:
    return {
        "db_id": str(client.db_id),
        "client_id": client.client_id,
        "name": client.name,
        "secret_hash": client.secret_hash,
        "redirect_uris": client.redirect_uris,
        "grant_types": client.grant_types,
        "scopes": client.scopes,
        "token_endpoint_auth_method": client.token_endpoint_auth_method,
        "is_public": client.is_public,
        # LoadedClient.jwks bare `dict | None` (client_validation.py, ezen a modulon
        # kívüli, nem érintett kód) — a cast csak a kimenő típust, nem a mezőolvasást
        # tisztázza pyright számára.
        "jwks": client.jwks,  # pyright: ignore[reportUnknownMemberType]
    }


def _loaded_client_from_dict(data: dict[str, object]) -> LoadedClient:
    return LoadedClient(
        db_id=UUID(str(data["db_id"])),
        client_id=str(data["client_id"]),
        name=str(data["name"]),
        secret_hash=data.get("secret_hash"),  # type: ignore[arg-type]
        redirect_uris=list(data.get("redirect_uris") or []),  # type: ignore[arg-type]
        grant_types=list(data.get("grant_types") or []),  # type: ignore[arg-type]
        scopes=list(data.get("scopes") or []),  # type: ignore[arg-type]
        token_endpoint_auth_method=str(data["token_endpoint_auth_method"]),
        is_public=bool(data["is_public"]),
        jwks=data.get("jwks"),  # type: ignore[arg-type]
    )


# --- admin denylist (Phase 3-ban admin API mögé kerül) ----------------------------------

def _revoke_issued_tokens(client_id_url: str) -> None:
    """Denylistre tétel esetén a már kiadott (élő) access/refresh tokeneket is azonnal
    visszavonjuk — ugyanaz a minta, mint a DCR-kliens admin-revoke-nál
    (services/oauth/client_admin.py::revoke_client). Enélkül egy denylistelt CIMD-kliens
    korábban kiadott tokenjei a lejáratukig tovább élnének."""
    synthetic_id = _synthetic_db_id(client_id_url)
    with SessionLocal() as db:
        db.query(oauth_access_tokens_model.OAuthAccessToken).filter(
            oauth_access_tokens_model.OAuthAccessToken.cimd_client_id == client_id_url,
            ~oauth_access_tokens_model.OAuthAccessToken.revoked,
        ).update({"revoked": True}, synchronize_session=False)
        db.query(oauth_refresh_tokens_model.OAuthRefreshToken).filter(
            oauth_refresh_tokens_model.OAuthRefreshToken.client_id == synthetic_id,
            ~oauth_refresh_tokens_model.OAuthRefreshToken.revoked,
        ).update({"revoked": True}, synchronize_session=False)
        db.commit()


def deny(client_id_url: str) -> None:
    store.cimd_deny(client_id_url)
    _revoke_issued_tokens(client_id_url)
    audit.record_done(AuditAction.OAUTH_CIMD_CLIENT_DENIED, client_id=client_id_url)
    logger.auth(False, {"event": "CIMDClientDenied", "client_id_url": str(client_id_url)}, "CIMD client_id denylistre téve.")


def undeny(client_id_url: str) -> None:
    audit.record_now(AuditAction.OAUTH_CIMD_CLIENT_UNDENIED, client_id=client_id_url)
    store.cimd_undeny(client_id_url)
    logger.auth(False, {"event": "CIMDClientUndenied", "client_id_url": str(client_id_url)}, "CIMD client_id levéve a denylistről.")


# --- orchestrator ------------------------------------------------------------------------

def fetch_client_metadata(client_id_url: str) -> LoadedClient | None:
    """A `client_id_url` alatti CIMD-dokumentum betöltése (cache -> denylist -> fetch ->
    validáció -> cache). Bármilyen hiba (letiltva, denylisted, hálózati hiba, érvénytelen
    dokumentum) csendes `None`-t ad — ugyanaz a szerződés, mint
    `client_validation.load_client`-nél, hogy a hívó ne tudjon "kliens létezik, de hibás"
    vs. "kliens nem létezik" közt különbséget tenni (nincs enumeráció-oldali infoleak)."""
    if not config.OAUTH_CIMD_ENABLED:
        return None
    if not is_cimd_client_id(client_id_url):
        return None
    if store.cimd_is_denied(client_id_url):
        return None

    cached = store.cimd_get_cached(client_id_url)
    if cached is not None:
        try:
            return _loaded_client_from_dict(cached)
        except (KeyError, ValueError, TypeError):
            # SECURITY: egy sérült/váratlan-alakú cache-bejegyzés cache-missként
            # kezelendő (friss fetch-csel folytatva), sosem szabad ezen elszállnia
            # a hívó OAuth-flow-nak.
            logger.error(
                False, {"client_id_url": str(client_id_url)}, "CIMD cache entry corrupt, refetching.")

    doc = _safe_fetch_json(client_id_url)
    if doc is None:
        return None
    client = _validate_document(doc, client_id_url)
    if client is None:
        return None

    store.cimd_cache_put(
        client_id_url, _loaded_client_to_dict(client), config.OAUTH_CIMD_CACHE_TTL_SECONDS)
    return client
