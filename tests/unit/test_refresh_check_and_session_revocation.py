"""RefreshTokenCheck strict/lenient mód + revoke_user_sessions (sqlite, a modellek valódi tábláival)."""
import datetime
import hashlib
import importlib
import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from conftest import _prepare_env

_prepare_env()

config = importlib.import_module("core").config
check_mod = importlib.import_module("services.auth.token.refresh.refreshcheck")
rev_mod = importlib.import_module("services.auth.token.session_revocation")
access_model = importlib.import_module("models.auth.oauth_access_tokens_model")
refresh_model = importlib.import_module("models.auth.oauth_refresh_tokens_model")


@pytest.fixture()
def db(monkeypatch):
    engine = create_engine("sqlite://")
    for t in (access_model.OAuthAccessToken, refresh_model.OAuthRefreshToken):
        try:
            t.__table__.create(engine)
        except Exception as exc:  # pragma: no cover - sqlite nem támogat valamit
            pytest.skip(f"sqlite nem építi fel a táblát: {exc}")
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr(check_mod, "SessionLocal", factory)
    monkeypatch.setattr(rev_mod, "SessionLocal", factory)
    monkeypatch.setattr(rev_mod, "_security_log", lambda ip, user_id: None)

    # sqlite a DateTime(timezone=True) oszlopot naive-ként adja vissza -> naive "most" a teszthez
    class _NaiveDatetime:
        timedelta = datetime.timedelta

        class datetime(datetime.datetime):
            @classmethod
            def now(cls, tz=None):
                return datetime.datetime.now()

    monkeypatch.setattr(check_mod, "datetime", _NaiveDatetime)
    return factory


def _add_pair(factory, user_id, raw_refresh, *, revoked=False, expires_in=3600, jti=None):
    now = datetime.datetime.now()
    aid = uuid.uuid4()
    with factory() as s:
        s.add(access_model.OAuthAccessToken(
            id=aid, user_id=user_id, client_id=uuid.uuid4(), name="t", token=jti or uuid.uuid4().hex, revoked=False,
            created_at=now, expires_at=now + datetime.timedelta(hours=1)))
        s.add(refresh_model.OAuthRefreshToken(
            id=hashlib.sha512(raw_refresh.encode()).hexdigest(), user_id=user_id,
            access_token_id=aid, revoked=revoked, created_at=now,
            expires_at=now + datetime.timedelta(seconds=expires_in)))
        s.commit()
    return aid


def test_strict_check_rejects_revoked_expired_missing(db):
    uid = uuid.uuid4()
    _add_pair(db, uid, "ok")
    _add_pair(db, uid, "rev", revoked=True)
    _add_pair(db, uid, "exp", expires_in=-10)
    assert check_mod.RefreshTokenCheck("1.1.1.1", "ok")() is True
    for tok in ("rev", "exp", "missing"):
        with pytest.raises(HTTPException) as exc:
            check_mod.RefreshTokenCheck("1.1.1.1", tok)()
        assert exc.value.status_code == 401


def test_lenient_check_allows_revoked_for_reuse_detection(db):
    _add_pair(db, uuid.uuid4(), "rev", revoked=True)
    assert check_mod.RefreshTokenCheck("1.1.1.1", "rev", strict=False)() is True


def test_revoke_user_sessions_revokes_all_but_kept(db):
    uid, other = uuid.uuid4(), uuid.uuid4()
    _add_pair(db, uid, "a", jti="jti-a")
    _add_pair(db, uid, "b", jti="jti-b")
    _add_pair(db, other, "c", jti="jti-c")
    assert rev_mod.revoke_user_sessions("1.1.1.1", uid, keep_jti="jti-a") == 1
    with db() as s:
        acc = {r.token: r.revoked for r in s.query(access_model.OAuthAccessToken)}
        ref = {r.id: r.revoked for r in s.query(refresh_model.OAuthRefreshToken)}
    assert acc == {"jti-a": False, "jti-b": True, "jti-c": False}
    h = lambda t: hashlib.sha512(t.encode()).hexdigest()  # noqa: E731
    assert ref == {h("a"): False, h("b"): True, h("c"): False}


def test_revoke_user_sessions_without_keep_revokes_everything(db):
    uid = uuid.uuid4()
    _add_pair(db, uid, "a")
    _add_pair(db, uid, "b")
    assert rev_mod.revoke_user_sessions("1.1.1.1", uid) == 2
