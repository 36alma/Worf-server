"""A webes audit felület saját belépése: engedélyezési lista fájlból, jelszó + TOTP, memóriában tartott munkamenet.

Az app szerepkörei itt nem számítanak, és az app a listát nem éri el. Egy folyamatra készült (egy uvicorn
worker); újraindításkor mindenki kijelentkezik.
"""
import hashlib
import re
import secrets
import threading
import time
from collections import deque
from dataclasses import dataclass

import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error, InvalidHashError

_HASHER = PasswordHasher()
# Ismeretlen névnél is ugyanannyi ideig tart az ellenőrzés.
_DUMMY_HASH = _HASHER.hash(secrets.token_urlsafe(32))
_NAME = re.compile(r"[A-Za-z0-9._-]{1,64}")
_TOTP_STEP = 30


@dataclass(frozen=True)
class Admin:
    name: str
    totp_secret: str
    password_hash: str


def new_admin(name: str, password: str) -> tuple[str, str]:
    """(a listafájl sora, otpauth URI)"""
    if not _NAME.fullmatch(name):
        raise SystemExit("A név csak betű, szám, pont, kötőjel és aláhúzás lehet.")
    secret = pyotp.random_base32()
    uri = pyotp.TOTP(secret).provisioning_uri(name=name, issuer_name="WORF audit")
    return f"{name}:{secret}:{_HASHER.hash(password)}", uri


def load_admins(path: str) -> dict[str, Admin]:
    """Minden belépéskor újraolvassa a hívó, így a törölt kezelő azonnal kiesik."""
    admins: dict[str, Admin] = {}
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            parts = line.strip().split(":", 2)
            if len(parts) == 3 and _NAME.fullmatch(parts[0]):
                admins[parts[0]] = Admin(parts[0], parts[1], parts[2])
    return admins


class Limiter:
    """Csúszó ablakos korlát kulcsonként."""

    def __init__(self, times: int, seconds: float) -> None:
        self.times, self.seconds = times, seconds
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.RLock()

    def _recent(self, key: str) -> deque[float]:
        hits = self._hits.setdefault(key, deque())
        limit = time.monotonic() - self.seconds
        while hits and hits[0] <= limit:
            hits.popleft()
        return hits

    def blocked(self, key: str) -> bool:
        with self._lock:
            return len(self._recent(key)) >= self.times

    def hit(self, key: str) -> None:
        with self._lock:
            if len(self._hits) > 10_000:  # kitalált nevekkel ne nőhessen korlátlanul
                self._hits = {name: hits for name, hits in list(self._hits.items()) if self._recent(name)}
            self._recent(key).append(time.monotonic())


class Sessions:
    """A tokennek csak a lenyomata marad a memóriában. A lejárat rögzített, használat nem hosszabbítja."""

    def __init__(self, seconds: int) -> None:
        self.seconds = seconds
        self._items: dict[str, tuple[str, str, float]] = {}
        self._used_steps: dict[str, int] = {}

    @staticmethod
    def _key(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()

    def _totp_ok(self, admin: Admin, code: str) -> bool:
        """Egy kód egyszer használható."""
        totp = pyotp.TOTP(admin.totp_secret)
        now = int(time.time())
        for offset in (-1, 0, 1):
            moment = now + offset * _TOTP_STEP
            step = moment // _TOTP_STEP
            if secrets.compare_digest(totp.at(moment).encode(), code.encode()):
                if step <= self._used_steps.get(admin.name, 0):
                    return False
                self._used_steps[admin.name] = step
                return True
        return False

    def login(self, admins: dict[str, Admin], name: str, password: str, code: str) -> str | None:
        admin = admins.get(name)
        try:
            _HASHER.verify(admin.password_hash if admin else _DUMMY_HASH, password)
        except (Argon2Error, InvalidHashError):
            return None
        if admin is None or not self._totp_ok(admin, code):
            return None
        now = time.monotonic()
        self._items = {key: item for key, item in self._items.items() if item[2] > now}
        token = secrets.token_urlsafe(32)
        self._items[self._key(token)] = (admin.name, admin.password_hash, now + self.seconds)
        return token

    def resolve(self, admins: dict[str, Admin], token: str) -> str | None:
        item = self._items.get(self._key(token))
        if item is None or item[2] <= time.monotonic():
            return None
        admin = admins.get(item[0])
        # a listáról levett vagy új jelszót kapott kezelő munkamenete megszűnik
        if admin is None or admin.password_hash != item[1]:
            return None
        return admin.name

    def logout(self, token: str) -> None:
        self._items.pop(self._key(token), None)
