"""RFC 8707 `resource` paraméter normalizálása.

A kliensek nem konzisztensek a trailing slash-ben — pl. Claude Code a
`/.well-known/oauth-protected-resource` discovery dokumentum trailing-slash
nélküli `resource` mezőjét (`https://host`) a saját URL-kezelése miatt
`https://host/` alakban küldi vissza a `/oauth/authorize` hívásban. Enélkül a
normalizálás nélkül a szerver két KÜLÖNBÖZŐ audience-ként kezelné a kettőt: a
kiadott access token `aud`-ja a kliens által küldött (trailing slash-es) alakot
kapná, a resource szerver (JWTTokenDecoded) viszont csak a kanonikus
(`config.OAUTH_RESOURCE_URI`, trailing slash nélküli) alakot fogadná el ->
audience-mismatch -> 401, minden kiadott tokennél, konzisztensen.
"""
from __future__ import annotations


def normalize_resource(value: str) -> str:
    """Levágja a záró '/'-t (kivéve, ha az érték csupán '/'), hogy a
    `https://host` és a `https://host/` ugyanarra a resource-ra oldódjon fel."""
    stripped = value.rstrip("/")
    return stripped or value
