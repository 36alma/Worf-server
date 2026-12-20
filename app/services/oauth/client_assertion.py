"""RFC 7523 §2.2 (JWT Bearer client assertion) kliens-hitelesítés `private_key_jwt`
klienseknek. A kliens egy saját maga aláírt, rövid életű JWT-t (`client_assertion`)
küld a `client_secret` helyett — a szerver csak a kliens regisztrációkor megadott
publikus kulcsát (jwks) ismeri, a privát kulcs sosem hagyja el a klienst.
"""
from __future__ import annotations

import json

import jwt
from cryptography.hazmat.primitives.asymmetric.ec import EllipticCurvePublicKey
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
from jwt import algorithms as jwt_algorithms

from core import config
from services.oauth import client_validation, oauth_errors, store
from services.oauth.client_validation import LoadedClient

# RFC 7521 §4.2 szabványos client_assertion_type érték.
JWT_BEARER_ASSERTION_TYPE = "urn:ietf:params:oauth:client-assertion-type:jwt-bearer"

# SECURITY: allow-list — a JWT fejlécben deklarált `alg` mezőben SOHA nem szabad
# megbízni ellenőrizetlenül ("alg confusion" / "none" algoritmus támadás elleni védelem).
_ALLOWED_ALGS = ("RS256", "ES256")
# Az assertion max. élettartama a kiállítástól számítva (RFC 7523 ajánlás: rövid élettartam).
_MAX_ASSERTION_LIFETIME_SECONDS = 300
# A kliens órája sosem lesz tökéletesen szinkronban a szerverével — enélkül egy
# másodperc-kerekítésű `iat` (pl. iat == szerveridő + 0,x mp) rendszeresen
# ImmatureSignatureError-t okozna. Csak iat/exp ellenőrzésre vonatkozik.
_CLOCK_SKEW_LEEWAY_SECONDS = 10

_GENERIC_ERROR = "Érvénytelen client_assertion."


def _token_endpoint() -> str:
    return f"{config.OAUTH_ISSUER.rstrip('/')}/oauth/token"


def _public_key_from_jwk(jwk: dict[str, object], alg: str) -> RSAPublicKey | EllipticCurvePublicKey | None:
    kty = jwk.get("kty")
    jwk_json = json.dumps(jwk)
    # SECURITY: from_jwk() elfogadna egy privát komponenseket (pl. RSA "d") tartalmazó
    # JWK-t is — a regisztrált jwks-nek kizárólag publikus kulcsot szabad tartalmaznia,
    # ezért explicit típusellenőrzéssel utasítjuk el, ha mégsem az.
    if kty == "RSA" and alg == "RS256":
        key = jwt_algorithms.RSAAlgorithm.from_jwk(jwk_json)
        return key if isinstance(key, RSAPublicKey) else None
    if kty == "EC" and alg == "ES256":
        key = jwt_algorithms.ECAlgorithm.from_jwk(jwk_json)
        return key if isinstance(key, EllipticCurvePublicKey) else None
    return None


def verify_client_assertion(assertion: str) -> LoadedClient:  # noqa: C901
    """Ellenőrzi a `client_assertion` JWT-t a kliens regisztrált JWKS-e ellen, és
    visszaadja a hitelesített klienst. Hibánál mindig `oauth_errors.invalid_client`
    (nincs részletközlés, ahogy a secret-alapú hitelesítésnél sem)."""
    try:
        header = jwt.get_unverified_header(assertion)
    except jwt.InvalidTokenError:
        raise oauth_errors.invalid_client(_GENERIC_ERROR)
    alg = header.get("alg")
    kid = header.get("kid")
    if alg not in _ALLOWED_ALGS or not kid:
        raise oauth_errors.invalid_client(_GENERIC_ERROR)

    try:
        unverified = jwt.decode(assertion, options={"verify_signature": False})
    except jwt.InvalidTokenError:
        raise oauth_errors.invalid_client(_GENERIC_ERROR)
    # RFC 7523 §3: iss == sub == client_id.
    candidate_client_id = unverified.get("iss")
    if not candidate_client_id or candidate_client_id != unverified.get("sub"):
        raise oauth_errors.invalid_client(_GENERIC_ERROR)

    client = client_validation.load_client(candidate_client_id)
    if (client is None or client.token_endpoint_auth_method != "private_key_jwt"
            or not client.jwks):
        raise oauth_errors.invalid_client()

    jwk = next((k for k in client.jwks.get("keys", []) if k.get("kid") == kid), None)
    if jwk is None:
        raise oauth_errors.invalid_client()
    public_key = _public_key_from_jwk(jwk, alg)
    if public_key is None:
        raise oauth_errors.invalid_client()

    try:
        payload = jwt.decode(
            assertion, key=public_key, algorithms=[alg], audience=_token_endpoint(),
            leeway=_CLOCK_SKEW_LEEWAY_SECONDS,
            options={"require": ["exp", "iat", "jti"]})
    except jwt.InvalidTokenError:
        raise oauth_errors.invalid_client(_GENERIC_ERROR)

    if payload.get("iss") != client.client_id or payload.get("sub") != client.client_id:
        raise oauth_errors.invalid_client(_GENERIC_ERROR)
    if payload["exp"] - payload["iat"] > _MAX_ASSERTION_LIFETIME_SECONDS:
        raise oauth_errors.invalid_client("A client_assertion élettartama túl hosszú.")

    # SECURITY: replay-védelem — egy client_assertion csak egyszer használható fel.
    ttl = max(int(payload["exp"] - payload["iat"]), 1)
    if not store.mark_client_assertion_jti(str(payload["jti"]), ttl):
        raise oauth_errors.invalid_client("A client_assertion már felhasználásra került.")

    return client
