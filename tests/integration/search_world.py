"""Valódi Postgres-világ a kereső tesztjeihez.

Minden futás SAJÁT, eldobható adatbázist hoz létre a teljes migrációs lánccal, ezért meglévő adathoz sosem nyúl. Ha a
tesztkörnyezet adatbázisa nem érhető el (vagy nem hozhat létre adatbázist), a tesztek kimaradnak."""
import datetime
import os
import uuid
from pathlib import Path

import jwt
import psycopg2
import pytest
from psycopg2 import sql

from conftest import _prepare_env

_prepare_env()

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402

from core import config  # noqa: E402
from db.session import SessionLocal, engine as default_engine  # noqa: E402
from models import (  # noqa: E402
    FileGroupSharesModel,
    Files,
    FileSharesModel,
    FolderGroupSharesModel,
    Folders,
    FolderSharesModel,
    MeetingAgendaItem,
    MeetingMinutes,
    MeetingMinutesStatus,
    group_members_models,
    group_permissions_model,
    group_role_permission_model,
    group_roles_model,
    groups_model,
    oauth_access_tokens_model,
    permission_model,
    post_model,
    role_model,
    role_permission_model,
    task_comment_model,
    task_model,
    user_model,
)

APP_DIR = Path(__file__).resolve().parents[2] / "app"
TASK_READ, COMMENT_READ = "group.task.read", "group.task.comment.read"
POST_READ, MINUTES_READ = "group.post.read", "group.minutes.read"
ALL_GROUP_PERMISSIONS = (TASK_READ, COMMENT_READ, POST_READ, MINUTES_READ)
ALL_GLOBAL_PERMISSIONS = ("post.get.global", "group.get.user")
UTC = datetime.timezone.utc


def now() -> datetime.datetime:
    return datetime.datetime.now(UTC)


def _connect(database: str):
    connection = psycopg2.connect(
        host=os.environ["DB_HOST"], port=os.environ["DB_PORT"], user=os.environ["DB_USER"],
        password=os.environ["DB_PASS"], dbname=database, connect_timeout=3)
    connection.autocommit = True
    return connection


def _admin(statement: str, name: str) -> None:
    connection = _connect(os.environ["DB_NAME"])
    try:
        with connection.cursor() as cursor:
            cursor.execute(sql.SQL(statement).format(sql.Identifier(name)))
    finally:
        connection.close()


class SearchWorld:
    """Segédek a felhasználók, jogok és tartalmak felépítéséhez. Minden metódus a létrehozott sor azonosítóját adja."""

    def __init__(self) -> None:
        self.database = f"worf_search_{uuid.uuid4().hex[:12]}"
        try:
            _admin("CREATE DATABASE {}", self.database)
            _admin("ALTER DATABASE {} SET synchronous_commit = off", self.database)  # gyorsabb tesztadat-felépítés
        except psycopg2.Error as exc:
            pytest.skip(f"Nincs elérhető teszt-Postgres: {type(exc).__name__}")
        self._migrate()
        self.engine = create_engine(default_engine.url.set(database=self.database))
        # Helyben kötjük át, mert a szolgáltatás- és auth-modulok ugyanezt a `SessionLocal` objektumot importálták.
        SessionLocal.configure(bind=self.engine)

    def _migrate(self) -> None:
        with pytest.MonkeyPatch.context() as monkeypatch:
            monkeypatch.setenv("DB_NAME", self.database)
            alembic_config = Config()
            alembic_config.set_main_option("script_location", str(APP_DIR / "alembic"))
            command.upgrade(alembic_config, "head")

    def dispose(self) -> None:
        SessionLocal.configure(bind=default_engine)
        self.engine.dispose()
        _admin("DROP DATABASE IF EXISTS {} WITH (FORCE)", self.database)

    def add(self, row) -> uuid.UUID:
        with SessionLocal() as session:
            session.add(row)
            session.commit()
            return row.id

    def add_all(self, rows: list) -> None:
        with SessionLocal() as session:
            session.add_all(rows)
            session.commit()

    def execute(self, statement: str, **parameters) -> None:
        with SessionLocal() as session:
            session.execute(text(statement), parameters)
            session.commit()

    def _named(self, model, name: str) -> uuid.UUID:
        with SessionLocal() as session:
            found = session.query(model.id).filter(model.name == name).first()
        return found[0] if found else self.add(model(name=name))

    def user(self, permissions: tuple[str, ...] = ALL_GLOBAL_PERMISSIONS, active: bool = True) -> uuid.UUID:
        """Felhasználó saját globális szerepkörrel, amely a megadott jogokat adja."""
        name = f"user-{uuid.uuid4().hex[:10]}"
        role_id = self.add(role_model.Role(name=name))
        for permission in permissions:
            permission_id = self._named(permission_model.Permission, permission)
            self.add(role_permission_model.RolePermission(role_id=role_id, permission_id=permission_id))
        return self.add(user_model.User(
            username=name, email=f"{name}@example.com", password="x", full_name=name, is_active=active, role_id=role_id))

    def group(self, name: str, description: str | None = None) -> uuid.UUID:
        return self.add(groups_model.Groups(name=name, description=description))

    def join(self, group_id: uuid.UUID, user_id: uuid.UUID, permissions: tuple[str, ...] = ALL_GROUP_PERMISSIONS) -> None:
        role_id = self.add(group_roles_model.GroupRoles(group_id=group_id, name=f"role-{uuid.uuid4().hex[:8]}"))
        for permission in permissions:
            permission_id = self._named(group_permissions_model.GroupPermissions, permission)
            self.add(group_role_permission_model.GroupRolePermission(group_role_id=role_id, group_permission_id=permission_id))
        self.add(group_members_models.GroupMembers(group_id=group_id, user_id=user_id, group_role_id=role_id))

    def task(self, group_id: uuid.UUID, summary: str, **fields) -> uuid.UUID:
        fields.setdefault("issue_key", f"T{uuid.uuid4().hex[:12].upper()}")
        return self.add(task_model.Task(group_id=group_id, summary=summary, **fields))

    def comment(self, task_id: uuid.UUID, comment: str, author_id: uuid.UUID | None = None) -> uuid.UUID:
        return self.add(task_comment_model.TaskComment(task_id=task_id, comment=comment, author_id=author_id))

    def post(self, title: str, author_id: uuid.UUID, group_id: uuid.UUID | None = None, content: str = "-", **fields) -> uuid.UUID:
        return self.add(post_model.Post(
            title=title, content=content, author_id=author_id, group_id=group_id, is_global=fields.pop("is_global", group_id is None),
            **fields))

    def minutes(self, group_id: uuid.UUID, subject: str, **fields) -> uuid.UUID:
        fields.setdefault("status", MeetingMinutesStatus.APPROVED)
        return self.add(MeetingMinutes(group_id=group_id, subject=subject, meeting_date=now(), **fields))

    def agenda(self, minutes_id: uuid.UUID, title: str, content: str | None = None) -> uuid.UUID:
        return self.add(MeetingAgendaItem(minutes_id=minutes_id, sort_order=1, title=title, content_html=content))

    def folder(self, owner_id: uuid.UUID, name: str = "Mappa", group_id: uuid.UUID | None = None, parent: uuid.UUID | None = None, **fields) -> uuid.UUID:
        return self.add(Folders(
            name=name, owner_id=owner_id, scope="group" if group_id else "private", group_id=group_id,
            parent_folder_id=parent, **fields))

    def file(self, owner_id: uuid.UUID, name: str, group_id: uuid.UUID | None = None, folder_id: uuid.UUID | None = None, **fields) -> uuid.UUID:
        return self.add(Files(
            original_name=name, owner_id=owner_id, scope="group" if group_id else "private", group_id=group_id,
            folder_id=folder_id, **fields))

    def share_file(self, file_id: uuid.UUID, owner_id: uuid.UUID, user_id: uuid.UUID | None = None, group_id: uuid.UUID | None = None, **flags) -> None:
        if user_id:
            self.add(FileSharesModel(file_id=file_id, shared_with_user_id=user_id, shared_by_user_id=owner_id, **flags))
        if group_id:
            self.add(FileGroupSharesModel(file_id=file_id, group_id=group_id, shared_by_user_id=owner_id, **flags))

    def share_folder(self, folder_id: uuid.UUID, owner_id: uuid.UUID, user_id: uuid.UUID | None = None, group_id: uuid.UUID | None = None, **flags) -> None:
        if user_id:
            self.add(FolderSharesModel(folder_id=folder_id, shared_with_user_id=user_id, shared_by_user_id=owner_id, **flags))
        if group_id:
            self.add(FolderGroupSharesModel(folder_id=folder_id, group_id=group_id, shared_by_user_id=owner_id, **flags))

    def token(self, user_id: uuid.UUID, scope: str | None = None, revoked: bool = False) -> str:
        """Valódi access token az adatbázisban nyilvántartva. A `scope` megadásával külső OAuth-kliens tokenje."""
        jti, expires = uuid.uuid4().hex, now() + datetime.timedelta(hours=1)
        # A sorban mindig van kliens (CHECK constraint); a külső kliens tokenjét a JWT `client_id` claimje jelzi.
        self.add(oauth_access_tokens_model.OAuthAccessToken(
            user_id=user_id, name="teszt", token=jti, expires_at=expires, revoked=revoked,
            cimd_client_id="https://client.example.com/oauth"))
        payload = {
            "sub": str(user_id), "jti": jti, "exp": int(expires.timestamp()),
            "iss": config.OAUTH_ISSUER, "aud": config.OAUTH_RESOURCE_URI}
        if scope is not None:
            payload.update(client_id="https://client.example.com/oauth", scope=scope)
        return jwt.encode(payload, config.AUTH_JWT_SECRET, algorithm=config.AUTH_JWT_ALGORITHM)
