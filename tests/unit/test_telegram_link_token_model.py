"""A TelegramLinkToken <-> User kapcsolat: nincs mapper-figyelmeztetés, és a felhasználó tokennel együtt törölhető."""
import warnings

from sqlalchemy import create_engine, event
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.exc import SAWarning
from sqlalchemy.orm import Session, configure_mappers

from models import TelegramLinkToken, user_model


def test_mappers_configure_without_warnings():
    with warnings.catch_warnings():
        warnings.simplefilter("error", SAWarning)
        configure_mappers()

    assert user_model.User.telegram_tokens.property.back_populates == "user"
    assert not hasattr(user_model.User, "telegram_link_tokens")


def test_user_with_link_token_can_be_deleted():
    engine = create_engine("sqlite://")
    event.listen(engine, "connect", lambda conn, _: conn.execute("PRAGMA foreign_keys=ON"))
    # A JSONB-t a sqlite nem ismeri; az érintett táblák ehhez a teszthez nem kellenek.
    metadata = user_model.User.metadata
    metadata.create_all(engine, tables=[
        table for table in metadata.sorted_tables
        if not any(isinstance(column.type, JSONB) for column in table.columns)])

    with Session(engine) as session:
        user = user_model.User(username="u", email="u@example.com", password="x")
        session.add(user)
        session.flush()
        session.add(TelegramLinkToken(token="t", user_id=user.id))
        session.commit()

        session.delete(user)
        session.commit()

        assert session.query(TelegramLinkToken).count() == 0
