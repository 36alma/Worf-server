"""Telegram-összekapcsolás: kódkérés, felhasználás, lejárat, és a bot `/link` parancsa."""
import asyncio
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from api.v1 import telegram_routes
from core import config
from db.base import Base
from models import TelegramLinkToken, user_model
from services.telegram import link as link_module
from services.telegram.link import TelegramLink


@pytest.fixture()
def factory(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine, tables=[user_model.User.__table__, TelegramLinkToken.__table__])
    session_factory = sessionmaker(bind=engine, autoflush=False)
    monkeypatch.setattr(link_module, "SessionLocal", session_factory)
    monkeypatch.setattr(link_module, "CheckUserIdExists", lambda **_: True)
    monkeypatch.setattr(TelegramLink, "_send_connected_notification", lambda self, user_id: None)
    yield session_factory
    engine.dispose()


def _user(factory, name="anna", **fields):
    with factory() as session:
        user = user_model.User(username=name, email=f"{name}@example.com", password="x", **fields)
        session.add(user)
        session.commit()
        return user.id


def _telegram_id(factory, user_id):
    with factory() as session:
        return session.get(user_model.User, user_id).telegram_id


def _status(code, telegram_id=42):
    with pytest.raises(HTTPException) as error:
        TelegramLink().checktoken(telegram_id=telegram_id, rawsecret=code)
    return error.value.status_code


def test_code_links_the_account_and_is_stored_hashed(factory):
    user_id = _user(factory)
    code = TelegramLink().createtoken(user_id=user_id)
    with factory() as session:
        assert code not in session.query(TelegramLinkToken).one().token

    TelegramLink().checktoken(telegram_id=42, rawsecret=code.lower())

    assert _telegram_id(factory, user_id) == 42
    with factory() as session:
        token = session.query(TelegramLinkToken).one()
        assert token.used and token.used_at is not None


def test_code_works_only_once(factory):
    user_id = _user(factory)
    code = TelegramLink().createtoken(user_id=user_id)
    TelegramLink().checktoken(telegram_id=42, rawsecret=code)

    assert _status(code, telegram_id=43) == 409
    assert _telegram_id(factory, user_id) == 42


def test_new_code_replaces_the_old_one(factory):
    user_id = _user(factory)
    old = TelegramLink().createtoken(user_id=user_id)
    new = TelegramLink().createtoken(user_id=user_id)

    assert _status(old) == 404
    TelegramLink().checktoken(telegram_id=42, rawsecret=new)
    assert _telegram_id(factory, user_id) == 42


def test_expired_code_is_rejected(factory):
    user_id = _user(factory)
    code = TelegramLink().createtoken(user_id=user_id)
    with factory() as session:
        session.query(TelegramLinkToken).one().expired_at = datetime.now(config.Timezone_OBJ) - timedelta(seconds=1)
        session.commit()

    assert _status(code) == 440
    assert _telegram_id(factory, user_id) is None


def test_inactive_user_is_rejected(factory):
    code = TelegramLink().createtoken(user_id=_user(factory, is_active=False))
    assert _status(code) == 403


def test_telegram_account_of_another_user_leaves_the_code_unused(factory):
    _user(factory, "bela", telegram_id=42)
    user_id = _user(factory)
    code = TelegramLink().createtoken(user_id=user_id)

    assert _status(code, telegram_id=42) == 409

    TelegramLink().checktoken(telegram_id=43, rawsecret=code)
    assert _telegram_id(factory, user_id) == 43


def test_failed_notification_does_not_undo_the_link(factory, monkeypatch):
    def fail(self, user_id):
        raise RuntimeError("smtp")
    monkeypatch.setattr(TelegramLink, "_send_connected_notification", fail)
    user_id = _user(factory)

    TelegramLink().checktoken(telegram_id=42, rawsecret=TelegramLink().createtoken(user_id=user_id))

    assert _telegram_id(factory, user_id) == 42


def _send_link(args, chat_type="private"):
    message = SimpleNamespace(chat=SimpleNamespace(type=chat_type), reply_text=AsyncMock())
    update = SimpleNamespace(message=message, effective_user=SimpleNamespace(id=42))
    asyncio.run(telegram_routes.Telegram_Api().link(update, SimpleNamespace(args=args)))
    return message.reply_text.await_args.args[0]


def test_bot_command_links_the_account(factory):
    user_id = _user(factory)
    code = TelegramLink().createtoken(user_id=user_id)

    assert _send_link([code]) == "Sikeres összekapcsolás."
    assert _telegram_id(factory, user_id) == 42


def test_bot_command_reports_wrong_usage(factory):
    user_id = _user(factory)
    code = TelegramLink().createtoken(user_id=user_id)

    assert _send_link([]) == "Használat: /link KÓD"
    assert _send_link(["ROSSZ1"]).startswith("Nem sikerült")
    assert "privát" in _send_link([code], chat_type="group")
    assert _telegram_id(factory, user_id) is None


def test_bot_command_ignores_edited_messages(factory):
    update = SimpleNamespace(message=None, effective_user=SimpleNamespace(id=42))
    asyncio.run(telegram_routes.Telegram_Api().link(update, SimpleNamespace(args=["X"])))
