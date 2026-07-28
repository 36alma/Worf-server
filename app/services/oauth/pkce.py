"""PKCE (Proof Key for Code Exchange, RFC 7636) — csak S256.

Az OAuth 2.1 minden kliensnek kötelezővé teszi a PKCE-t, és a Worf kizárólag az `S256`
metódust fogadja el (a `plain` elutasított).
"""
import base64
import hashlib
import hmac
import re

# code_verifier: 43–128 karakter az [A-Za-z0-9-._~] halmazból (RFC 7636 §4.1).
_VERIFIER_RE = re.compile(r"^[A-Za-z0-9\-._~]{43,128}$")
# code_challenge (S256): base64url(SHA256(verifier)) padding nélkül -> pontosan 43 karakter.
_CHALLENGE_RE = re.compile(r"^[A-Za-z0-9\-_]{43}$")

S256 = "S256"


def is_valid_code_verifier(verifier: str) -> bool:
    return bool(verifier) and _VERIFIER_RE.match(verifier) is not None


def is_valid_code_challenge(challenge: str) -> bool:
    return bool(challenge) and _CHALLENGE_RE.match(challenge) is not None


def compute_s256_challenge(verifier: str) -> str:
    """A verifierből az S256 challenge: base64url(SHA256(verifier)) padding nélkül."""
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def verify_s256(code_verifier: str, code_challenge: str) -> bool:
    """A bemutatott `code_verifier` illeszkedik-e a tárolt S256 `code_challenge`-hez.

    Konstans idejű összehasonlítás (hmac.compare_digest) a timing-oldalcsatorna ellen.
    """
    if not is_valid_code_verifier(code_verifier):
        return False
    expected = compute_s256_challenge(code_verifier)
    return hmac.compare_digest(expected, code_challenge)
