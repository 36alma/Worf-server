"""ShareLinkService unit tesztjei: letrehozas/listazas/visszavonas, valamint
a publikus beavaltas egysegesitett hibakezelese (nem letezo/lejart/visszavont/
rossz jelszo mind ugyanazt a hibat adja - nincs informacio-szivargas)."""
import datetime
import importlib
import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from conftest import _prepare_env

_prepare_env()

from core import logger as logger_singleton  # noqa: E402
from db.base import Base  # noqa: E402
from models.user.user_model import User  # noqa: E402
from models.group.groups_model import Groups  # noqa: E402
from models.group.group_members_models import GroupMembers  # noqa: E402
from models.files.files import Files  # noqa: E402
from models.files.folders import Folders  # noqa: E402
from models.files.files_shares import FileSharesModel  # noqa: E402
from models.files.file_group_shares import FileGroupSharesModel  # noqa: E402
from models.files.folder_shares import FolderSharesModel  # noqa: E402
from models.files.folder_group_shares import FolderGroupSharesModel  # noqa: E402
from models.files.files_audit_logs import FileAuditLog  # noqa: E402
from models.files.files_audit_metadata import FileAuditMetadata  # noqa: E402
from models.files.file_share_links import FileShareLink  # noqa: E402

share_link_module = importlib.import_module("services.files.share_link_service")
audit_service_module = importlib.import_module("services.files.audit_service")
files_in = importlib.import_module("schemas.IN.files")

IP = "127.0.0.1"


class _AlwaysValidBearer:
    def __init__(self, bearer, ip):
        pass

    def __call__(self):
        return True


def _access_token_user_id(ip, access_token):
    return uuid.UUID(access_token)


@pytest.fixture(autouse=True)
def _silence_auth_log(monkeypatch):
    monkeypatch.setattr(logger_singleton, "auth", lambda *a, **k: None)


@pytest.fixture()
def session_factory():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine, tables=[
        User.__table__, Groups.__table__, GroupMembers.__table__,
        Files.__table__, Folders.__table__,
        FileSharesModel.__table__, FileGroupSharesModel.__table__,
        FolderSharesModel.__table__, FolderGroupSharesModel.__table__,
        FileAuditLog.__table__, FileAuditMetadata.__table__,
        FileShareLink.__table__,
    ])
    yield sessionmaker(autocommit=False, autoflush=False, bind=engine)
    engine.dispose()


@pytest.fixture()
def service(monkeypatch, session_factory):
    monkeypatch.setattr(share_link_module, "SessionLocal", session_factory)
    monkeypatch.setattr(audit_service_module, "SessionLocal", session_factory)
    monkeypatch.setattr(share_link_module, "BearerValidation_Class", _AlwaysValidBearer)
    monkeypatch.setattr(share_link_module, "AccessTokenUserID", _access_token_user_id)
    svc = share_link_module.ShareLinkService()
    monkeypatch.setattr(
        svc.storage, "presigned_get_url",
        lambda object_key, expires_in=None, force_attachment=True, **_: f"https://example.test/{object_key}")
    return svc


def _bearer(model_cls, user_id: uuid.UUID, **fields):
    return model_cls(Bearer=str(user_id), **fields)


def _make_user(session_factory, name: str) -> uuid.UUID:
    uid = uuid.uuid4()
    with session_factory() as session:
        session.add(User(
            id=uid, username=name, email=f"{name}@example.com",
            password="x", is_active=True))
        session.commit()
    return uid


@pytest.fixture()
def owner_id(session_factory) -> uuid.UUID:
    return _make_user(session_factory, "owner")


@pytest.fixture()
def other_id(session_factory) -> uuid.UUID:
    return _make_user(session_factory, "other")


def _make_file(session_factory, owner_id) -> uuid.UUID:
    fid = uuid.uuid4()
    with session_factory() as session:
        session.add(Files(
            id=fid, original_name="orig.txt", mime_type="text/plain", size_bytes=10,
            owner_id=owner_id, scope="private",
        ))
        session.commit()
    return fid


# ----------------------------------------------------------------------
# create / list / revoke
# ----------------------------------------------------------------------

def test_create_share_link_returns_plaintext_token_once(service, owner_id, session_factory):
    file_id = _make_file(session_factory, owner_id)
    body = _bearer(
        files_in.ShareLinkCreate, owner_id,
        file_id=service.file_id_codec.encode(file_id), permission="download")

    result = service.create_share_link(bearer=body, body=body, ip=IP)

    assert "." in result["token"]
    assert result["has_password"] is False

    with session_factory() as session:
        link = session.query(FileShareLink).one()
        # A DB-ben sose a nyers titok van, hanem a hashe.
        assert result["token"].split(".")[1] not in link.token_hash


def test_create_share_link_denied_for_non_owner_without_share_capability(
    service, owner_id, other_id, session_factory,
):
    file_id = _make_file(session_factory, owner_id)
    body = _bearer(
        files_in.ShareLinkCreate, other_id,
        file_id=service.file_id_codec.encode(file_id), permission="view")

    with pytest.raises(HTTPException) as exc:
        service.create_share_link(bearer=body, body=body, ip=IP)
    assert exc.value.status_code == 403


def test_list_and_revoke_share_link(service, owner_id, session_factory):
    file_id = _make_file(session_factory, owner_id)
    create_body = _bearer(
        files_in.ShareLinkCreate, owner_id,
        file_id=service.file_id_codec.encode(file_id))
    created = service.create_share_link(bearer=create_body, body=create_body, ip=IP)

    list_body = _bearer(
        files_in.ShareLinkList, owner_id, file_id=service.file_id_codec.encode(file_id))
    listed = service.list_share_links(bearer=list_body, body=list_body, ip=IP)
    assert len(listed["links"]) == 1
    # Az AES-GCM kodolas veletlen nonce-t hasznal, igy ket kulon encode()
    # hivas ugyanarra az UUID-ra kulonbozo stringet ad - a dekodolt UUID-t
    # hasonlitjuk ossze, nem a nyers stringet.
    assert (
        service.link_id_codec.decode(listed["links"][0]["link_id"])
        == service.link_id_codec.decode(created["link_id"])
    )

    revoke_body = _bearer(files_in.ShareLinkRevoke, owner_id, link_id=created["link_id"])
    revoked = service.revoke_share_link(bearer=revoke_body, body=revoke_body, ip=IP)
    assert revoked["status"] == "revoked"

    listed_after = service.list_share_links(bearer=list_body, body=list_body, ip=IP)
    assert listed_after["links"] == []


# ----------------------------------------------------------------------
# public redemption - unified error behaviour
# ----------------------------------------------------------------------

def test_redeem_share_link_happy_path(service, owner_id, session_factory):
    file_id = _make_file(session_factory, owner_id)
    create_body = _bearer(
        files_in.ShareLinkCreate, owner_id,
        file_id=service.file_id_codec.encode(file_id), permission="download")
    created = service.create_share_link(bearer=create_body, body=create_body, ip=IP)

    url = service.redeem_share_link(token=created["token"], password=None, ip=IP)

    assert url.startswith("https://example.test/")
    with session_factory() as session:
        link = session.query(FileShareLink).one()
        assert link.access_count == 1
        assert link.last_accessed_at is not None


def test_redeem_share_link_rejects_garbage_token(service):
    with pytest.raises(HTTPException) as exc:
        service.redeem_share_link(token="not-a-valid-token", password=None, ip=IP)
    assert exc.value.status_code == 404


def test_redeem_share_link_rejects_wrong_secret_with_unified_error(
    service, owner_id, session_factory,
):
    file_id = _make_file(session_factory, owner_id)
    create_body = _bearer(
        files_in.ShareLinkCreate, owner_id,
        file_id=service.file_id_codec.encode(file_id))
    created = service.create_share_link(bearer=create_body, body=create_body, ip=IP)
    lookup_id = created["token"].split(".")[0]
    tampered = f"{lookup_id}.wrong-secret"

    with pytest.raises(HTTPException) as exc:
        service.redeem_share_link(token=tampered, password=None, ip=IP)
    assert exc.value.status_code == 404


def test_redeem_share_link_rejects_after_revoke(service, owner_id, session_factory):
    file_id = _make_file(session_factory, owner_id)
    create_body = _bearer(
        files_in.ShareLinkCreate, owner_id,
        file_id=service.file_id_codec.encode(file_id))
    created = service.create_share_link(bearer=create_body, body=create_body, ip=IP)
    revoke_body = _bearer(files_in.ShareLinkRevoke, owner_id, link_id=created["link_id"])
    service.revoke_share_link(bearer=revoke_body, body=revoke_body, ip=IP)

    with pytest.raises(HTTPException) as exc:
        service.redeem_share_link(token=created["token"], password=None, ip=IP)
    assert exc.value.status_code == 404


def test_redeem_share_link_rejects_after_expiry(service, owner_id, session_factory):
    file_id = _make_file(session_factory, owner_id)
    past = (datetime.datetime.now() - datetime.timedelta(minutes=1)).isoformat()
    create_body = _bearer(
        files_in.ShareLinkCreate, owner_id,
        file_id=service.file_id_codec.encode(file_id), expires_at=past)
    created = service.create_share_link(bearer=create_body, body=create_body, ip=IP)

    with pytest.raises(HTTPException) as exc:
        service.redeem_share_link(token=created["token"], password=None, ip=IP)
    assert exc.value.status_code == 404


def test_redeem_share_link_requires_correct_password(service, owner_id, session_factory):
    file_id = _make_file(session_factory, owner_id)
    create_body = _bearer(
        files_in.ShareLinkCreate, owner_id,
        file_id=service.file_id_codec.encode(file_id), password="s3cr3t")
    created = service.create_share_link(bearer=create_body, body=create_body, ip=IP)

    with pytest.raises(HTTPException) as exc:
        service.redeem_share_link(token=created["token"], password="wrong", ip=IP)
    assert exc.value.status_code == 404

    with pytest.raises(HTTPException) as exc:
        service.redeem_share_link(token=created["token"], password=None, ip=IP)
    assert exc.value.status_code == 404

    url = service.redeem_share_link(token=created["token"], password="s3cr3t", ip=IP)
    assert url.startswith("https://example.test/")


# ----------------------------------------------------------------------
# csoportos fájl linkje csak a létrehozó tagságával együtt él
# ----------------------------------------------------------------------

@pytest.fixture()
def group_file(session_factory, owner_id, other_id):
    """Csoportos fájl; az `other` tag, de a megosztási jogát közvetlen megosztásból kapja."""
    group_id, file_id = uuid.uuid4(), uuid.uuid4()
    with session_factory() as session:
        session.add(Groups(id=group_id, name="csoport"))
        session.add(GroupMembers(group_id=group_id, user_id=other_id))
        session.add(Files(
            id=file_id, original_name="titkos.txt", mime_type="text/plain", size_bytes=10,
            owner_id=owner_id, scope="group", group_id=group_id))
        session.add(FileSharesModel(
            file_id=file_id, shared_with_user_id=other_id, shared_by_user_id=owner_id, can_share=True))
        session.commit()
    return file_id


def _leave(session_factory, user_id):
    with session_factory() as session:
        session.query(GroupMembers).filter(GroupMembers.user_id == user_id).delete()
        session.commit()


def test_group_link_dies_when_creator_is_no_longer_member(service, other_id, group_file, session_factory):
    body = _bearer(files_in.ShareLinkCreate, other_id, file_id=service.file_id_codec.encode(group_file))
    created = service.create_share_link(bearer=body, body=body, ip=IP)
    assert service.redeem_share_link(token=created["token"], password=None, ip=IP)

    # Csak a tagság szűnik meg, a link sora élő marad (régi kilépés vagy versenyhelyzet).
    _leave(session_factory, other_id)

    with pytest.raises(HTTPException) as exc:
        service.redeem_share_link(token=created["token"], password=None, ip=IP)
    assert exc.value.status_code == 404
    with session_factory() as session:
        assert session.query(FileShareLink).one().access_count == 1


def test_non_member_cannot_create_link_for_group_file(service, other_id, group_file, session_factory):
    _leave(session_factory, other_id)
    body = _bearer(files_in.ShareLinkCreate, other_id, file_id=service.file_id_codec.encode(group_file))
    with pytest.raises(HTTPException) as exc:
        service.create_share_link(bearer=body, body=body, ip=IP)
    assert exc.value.status_code == 403
