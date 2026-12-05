"""A jogosultság-dekorátorok párhuzamos kérések melletti izolációja.

A dekorátor-példány végpontonként egyetlen, a threadpoolban futó kérések között megosztott objektum.
Korábban a kérésenkénti állapot (`user_id`, szerepkör, `group_id`) a `self`-en élt, így két egyidejű kérés
felülírhatta egymás identitását a jogosultság-ellenőrzés közben. A tesztek egy barrierrel kényszerítik az
átfedést: mindkét szál feloldja a saját felhasználóját, és csak utána nyitja meg az első DB-sessiont.
"""
import importlib
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from fastapi import HTTPException, Request
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from conftest import _prepare_env

_prepare_env()

from db.base import Base  # noqa: E402
from models import (  # noqa: E402
    group_members_models,
    group_permissions_model,
    group_role_permission_model,
    group_roles_model,
    groups_model,
    permission_model,
    role_model,
    role_permission_model,
    user_model,
)

permissions_module = importlib.import_module("services.permissions.permissions")
group_permissions_module = importlib.import_module("services.permissions.group_permissions")

PERMISSION = "notification.read"
GROUP_PERMISSION = "group.calendar.event.read"


class _BarrierSessionFactory:
    """Minden szál első session-nyitásakor megvárja a másikat (így az identitás-feloldás már mindkettőnél lefutott)."""

    def __init__(self, factory: sessionmaker[Any], parties: int) -> None:
        self._factory = factory
        self._barrier = threading.Barrier(parties, timeout=5)
        self._seen = threading.local()

    def __call__(self):
        if not getattr(self._seen, "done", False):
            self._seen.done = True
            self._barrier.wait()
        return self._factory()


def _request() -> Request:
    return Request({"type": "http", "headers": [], "client": ("127.0.0.1", 1234)})


def _run_pair(call_a, call_b) -> tuple[Any, Any]:
    def _safe(call):
        try:
            return call()
        except HTTPException as exc:
            return exc.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        future_a = pool.submit(_safe, call_a)
        future_b = pool.submit(_safe, call_b)
        return future_a.result(timeout=10), future_b.result(timeout=10)


@pytest.fixture()
def factory(tmp_path):
    # File-backed: each thread needs its own connection, a shared one is not thread-safe.
    engine = create_engine(f"sqlite:///{tmp_path / 'perm.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine, tables=[
        user_model.User.__table__,
        groups_model.Groups.__table__,
        group_roles_model.GroupRoles.__table__,
        group_members_models.GroupMembers.__table__,
        group_permissions_model.GroupPermissions.__table__,
        group_role_permission_model.GroupRolePermission.__table__,
        role_model.Role.__table__,
        permission_model.Permission.__table__,
        role_permission_model.RolePermission.__table__,
    ])
    yield sessionmaker(autocommit=False, autoflush=False, bind=engine)
    engine.dispose()


def _patch_token_resolution(monkeypatch, module, tokens: dict[str, uuid.UUID]) -> None:
    class _NoopCheck:
        def __init__(self, ip: str, access_token: str) -> None:
            pass

        def __call__(self) -> bool:
            return True

    class _UserFromJti:
        def __init__(self, ip: str, jti: str) -> None:
            self.jti = jti

        def __call__(self) -> uuid.UUID:
            return tokens[self.jti]

    monkeypatch.setattr(module, "JWTTokenDecoded", lambda ip, token: {"sub": token})
    monkeypatch.setattr(module, "AccessTokenCheck", _NoopCheck)
    monkeypatch.setattr(module, "AccessTokenJTI", lambda ip, bearer: bearer)
    monkeypatch.setattr(module, "GetUserIdFromJti", _UserFromJti)
    monkeypatch.setattr(module, "get_client_ip", lambda request: "127.0.0.1")


def test_group_decorator_keeps_concurrent_identities_apart(monkeypatch, factory):
    member, outsider = uuid.uuid4(), uuid.uuid4()
    group_id, role_id, permission_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    with factory() as session:
        session.add(groups_model.Groups(id=group_id, name="Csoport"))
        session.add(group_roles_model.GroupRoles(id=role_id, group_id=group_id, name="Leader"))
        session.add(group_permissions_model.GroupPermissions(id=permission_id, name=GROUP_PERMISSION))
        session.add(group_role_permission_model.GroupRolePermission(
            group_role_id=role_id, group_permission_id=permission_id))
        session.add(group_members_models.GroupMembers(group_id=group_id, user_id=member, group_role_id=role_id))
        session.commit()

    _patch_token_resolution(monkeypatch, group_permissions_module, {"member": member, "outsider": outsider})
    monkeypatch.setattr(group_permissions_module, "SessionLocal", _BarrierSessionFactory(factory, 2))

    @group_permissions_module.RequiredGroupPermissions(GROUP_PERMISSION)
    def endpoint(user: dict[str, str], request: Request) -> str:
        return "ok"

    result_member, result_outsider = _run_pair(
        lambda: endpoint(user={"Bearer": "member", "group_id": str(group_id)}, request=_request()),
        lambda: endpoint(user={"Bearer": "outsider", "group_id": str(group_id)}, request=_request()),
    )

    assert result_member == "ok"
    assert result_outsider == 403


def test_global_decorator_keeps_concurrent_roles_apart(monkeypatch, factory):
    allowed_user, denied_user = uuid.uuid4(), uuid.uuid4()
    allowed_role, denied_role, permission_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    with factory() as session:
        session.add(permission_model.Permission(id=permission_id, name=PERMISSION, description="teszt"))
        session.add(role_permission_model.RolePermission(role_id=allowed_role, permission_id=permission_id))
        session.commit()

    roles = {allowed_user: allowed_role, denied_user: denied_role}
    _patch_token_resolution(monkeypatch, permissions_module, {"allowed": allowed_user, "denied": denied_user})
    monkeypatch.setattr(permissions_module, "GetUserRoleID", lambda ip, user_id: roles[user_id])
    monkeypatch.setattr(permissions_module, "SessionLocal", _BarrierSessionFactory(factory, 2))

    @permissions_module.RequiredPermissions(PERMISSION)
    def endpoint(user: dict[str, str], request: Request) -> str:
        return "ok"

    result_allowed, result_denied = _run_pair(
        lambda: endpoint(user={"Bearer": "allowed"}, request=_request()),
        lambda: endpoint(user={"Bearer": "denied"}, request=_request()),
    )

    assert result_allowed == "ok"
    assert result_denied == 403
