"""E-mail-megerősítés: a levélben kiküldött nyers tokennek egyeznie kell a tárolt hash-sel."""
import importlib
import pathlib

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from conftest import _prepare_env

_prepare_env()

core = importlib.import_module("core")
user_model = importlib.import_module("models.user.user_model")
role_model = importlib.import_module("models.permissions.role_model")
token_model = importlib.import_module("models.auth.email_verification_tokens_model")
schemas = importlib.import_module("schemas.IN")
send_mod = importlib.import_module("services.auth.email_verify.email_send")
verify_mod = importlib.import_module("services.auth.email_verify.emai_verify")

IP = "203.0.113.5"


@pytest.fixture()
def env(monkeypatch):
    engine = create_engine("sqlite://")
    for model in (role_model.Role, user_model.User, token_model.EmailVerificationTokens):
        model.__table__.create(engine)
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr(send_mod, "SessionLocal", factory)
    monkeypatch.setattr(verify_mod, "SessionLocal", factory)
    # az sqlite időzóna nélkül adja vissza a dátumokat
    monkeypatch.setattr(core.config, "Timezone_OBJ", None)

    # a mail sablon útvonala az app mappához relatív
    monkeypatch.chdir(pathlib.Path(send_mod.__file__).parents[3])

    mailed: list[str] = []

    class _Notifiers:
        def __init__(self, ip, types, message_obj):
            self.message = message_obj

        async def __call__(self):
            mailed.append(self.message.email_verification_token)

    monkeypatch.setattr(send_mod, "Notifiers", _Notifiers)

    with factory() as session:
        user = user_model.User(username="u", email="u@example.com", password="x")
        session.add(user)
        session.commit()
        user_id = user.id

    def verify(token):
        request = schemas.UserVerifyEmail.model_construct(email_verification_token=token)
        return verify_mod.EmailVerify(ip=IP, user=request)()

    def is_verified():
        with factory() as session:
            return session.get(user_model.User, user_id).email_verified

    yield lambda: send_mod.EmailSend(ip=IP, user_id=user_id)(), mailed, verify, is_verified
    engine.dispose()


def test_mailed_token_verifies_the_address_only_once(env):
    send, mailed, verify, is_verified = env
    send()
    assert verify(mailed[-1]) is True
    assert is_verified() is True
    with pytest.raises(HTTPException):
        verify(mailed[-1])


def test_stored_hash_and_unknown_token_are_rejected(env):
    send, mailed, verify, is_verified = env
    send()
    stored = verify_mod.hashlib.sha256(mailed[-1].encode()).hexdigest()
    for token in (stored, "ismeretlen"):
        with pytest.raises(HTTPException):
            verify(token)
    assert is_verified() is False
