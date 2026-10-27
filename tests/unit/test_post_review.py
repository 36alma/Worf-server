"""Jóváhagyási folyamat: beküldés, döntés, visszavonás, szabályok, láthatóság, kötelező jóváhagyás."""
import importlib
import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from conftest import _prepare_env

_prepare_env()

from db.base import Base  # noqa: E402
from models import post_model  # noqa: E402
from models.group.groups_model import Groups  # noqa: E402
from models.post.post_review import PostReview  # noqa: E402

rv = importlib.import_module("services.post.utils.review")
post_module = importlib.import_module("services.post.post")
svc_module = importlib.import_module("services.post.review")
PostServices = post_module.PostServices
Svc = svc_module.PostReviewServices

IP = "127.0.0.1"
AUTHOR, REVIEWER = uuid.uuid4(), uuid.uuid4()
GROUP = uuid.uuid4()


@pytest.fixture()
def Session(monkeypatch):
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(
        engine, tables=[post_model.Post.__table__, PostReview.__table__, Groups.__table__])  # type: ignore[list-item]
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr(rv, "SessionLocal", factory)
    all_module = importlib.import_module("services.post.utils.get.all")
    monkeypatch.setattr(all_module, "SessionLocal", factory)
    monkeypatch.setattr(Svc, "_notify", classmethod(lambda cls, **kw: None))
    monkeypatch.setattr(Svc, "_reviewers", classmethod(lambda cls, ip, db_post: [REVIEWER]))
    monkeypatch.setattr(svc_module, "GetUserFullName", lambda **kw: "Béla")
    monkeypatch.setattr(svc_module.PostServices, "notify_published", classmethod(lambda cls, **kw: None))
    return factory


def _post(Session, status="draft", is_global=True, group_id=None, author=AUTHOR):
    with Session() as s, s.begin():
        p = post_model.Post(
            title="t", content="c", is_global=is_global, group_id=group_id, category_id=None,
            author_id=author, status=status)
        s.add(p)
        s.flush()
        return p.id


def _status(Session, pid):
    with Session() as s:
        return s.get(post_model.Post, pid).status


def _code(fn, *a, **kw):
    with pytest.raises(HTTPException) as exc:
        fn(*a, **kw)
    return exc.value.status_code


def test_submit_and_approve(Session):
    pid = _post(Session)
    assert Svc.submit(ip=IP, user_id=AUTHOR, post_id=pid) == "pending_review"
    assert _status(Session, pid) == "pending_review"
    assert Svc.decide(ip=IP, user_id=REVIEWER, post_id=pid, approve=True, comment=None) == "published"
    assert _status(Session, pid) == "published"
    assert _code(Svc.decide, ip=IP, user_id=REVIEWER, post_id=pid, approve=True, comment=None) == 422  # már nem függő


def test_reject_needs_comment_and_returns_to_draft(Session):
    pid = _post(Session)
    Svc.submit(ip=IP, user_id=AUTHOR, post_id=pid)
    assert _code(Svc.decide, ip=IP, user_id=REVIEWER, post_id=pid, approve=False, comment="  ") == 422
    assert _status(Session, pid) == "pending_review"
    assert Svc.decide(ip=IP, user_id=REVIEWER, post_id=pid, approve=False, comment="Javítsd") == "draft"
    info = rv.GetLatestReview(ip=IP, post_id=pid)
    assert (info.decision, info.comment, info.reviewer_id) == ("rejected", "Javítsd", REVIEWER)
    Svc.submit(ip=IP, user_id=AUTHOR, post_id=pid)  # újra beküldhető
    assert rv.GetLatestReview(ip=IP, post_id=pid).decision == "pending"


def test_author_cannot_review_own_post_and_only_author_submits(Session):
    pid = _post(Session)
    assert _code(Svc.submit, ip=IP, user_id=REVIEWER, post_id=pid) == 403
    Svc.submit(ip=IP, user_id=AUTHOR, post_id=pid)
    assert _code(Svc.decide, ip=IP, user_id=AUTHOR, post_id=pid, approve=True, comment=None) == 403
    assert _status(Session, pid) == "pending_review"


def test_submit_only_from_draft_and_no_duplicates(Session):
    for status in ("published", "scheduled", "archived", "pending_review"):
        assert _code(Svc.submit, ip=IP, user_id=AUTHOR, post_id=_post(Session, status=status)) == 422


def test_withdraw(Session):
    pid = _post(Session)
    Svc.submit(ip=IP, user_id=AUTHOR, post_id=pid)
    assert _code(Svc.withdraw, ip=IP, user_id=REVIEWER, post_id=pid) == 403
    assert Svc.withdraw(ip=IP, user_id=AUTHOR, post_id=pid) == "draft"
    assert rv.GetLatestReview(ip=IP, post_id=pid).decision == "withdrawn"
    assert _code(Svc.decide, ip=IP, user_id=REVIEWER, post_id=pid, approve=True, comment=None) == 422


def test_scope_mismatch(Session):
    pid = _post(Session, is_global=False, group_id=GROUP)
    assert _code(Svc.submit, ip=IP, user_id=AUTHOR, post_id=pid) == 422                      # csoportos poszt globális úton
    assert _code(Svc.submit, ip=IP, user_id=AUTHOR, post_id=pid, scope="group") == 412        # group_id nélkül
    assert _code(Svc.submit, ip=IP, user_id=AUTHOR, post_id=pid, scope="group",
                 requester_group_id=uuid.uuid4()) == 403                                      # másik csoport
    assert Svc.submit(ip=IP, user_id=AUTHOR, post_id=pid, scope="group", requester_group_id=GROUP)


def test_pending_list_scoped_and_hides_deleted(Session):
    g1 = _post(Session, is_global=False, group_id=GROUP)
    glob = _post(Session)
    gone = _post(Session, is_global=False, group_id=GROUP)
    for p in (g1, glob, gone):
        rv.SubmitReview(ip=IP, post_id=p, requested_by=AUTHOR)
    with Session() as s, s.begin():
        import datetime
        s.get(post_model.Post, gone).deleted_at = datetime.datetime.now(datetime.timezone.utc)
    total, items = rv.ListPendingReviews(ip=IP, group_id=GROUP, page_number=1, limit=10)
    assert total == 1 and [i.post_id for i in items] == [g1]
    total, items = rv.ListPendingReviews(ip=IP, group_id=None, page_number=1, limit=10)
    assert total == 1 and [i.post_id for i in items] == [glob]


def test_group_setting_default_and_toggle(Session):
    with Session() as s, s.begin():
        s.add(Groups(id=GROUP, name="g"))
    assert rv.GroupReviewSetting.get(ip=IP, group_id=GROUP) is False
    rv.GroupReviewSetting.set(ip=IP, group_id=GROUP, required=True)
    assert rv.GroupReviewSetting.get(ip=IP, group_id=GROUP) is True
    assert _code(rv.GroupReviewSetting.set, ip=IP, group_id=uuid.uuid4(), required=True) == 404


def _policy(**kw):
    args = dict(ip=IP, user_id=AUTHOR, is_global=False, group_id=GROUP, current_status=None, new_status="published")
    args.update(kw)
    PostServices._enforce_review_policy(**args)


def test_review_policy(Session, monkeypatch):
    with Session() as s, s.begin():
        s.add(Groups(id=GROUP, name="g", require_post_review=True))
    has_review = {"value": False}
    monkeypatch.setattr(
        PostServices, "_has_group_permission", classmethod(lambda cls, **kw: has_review["value"]))
    assert _code(_policy, new_status="pending_review") == 422        # csak a submit viheti oda
    assert _code(_policy, current_status="pending_review", new_status="draft") == 422
    assert _code(_policy, current_status="pending_review", new_status=None, text_change=True) == 422
    assert _code(_policy) == 403                                      # kötelező jóváhagyás, nincs bírálói jog
    assert _code(_policy, new_status="scheduled") == 403
    _policy(new_status="draft")                                       # vázlat szabad
    _policy(current_status="published", new_status="published")       # nem státuszváltás
    _policy(is_global=True, group_id=None)                            # globálisra nincs csoport-szabály
    has_review["value"] = True
    _policy()                                                         # bíráló közvetlenül publikálhat
    rv.GroupReviewSetting.set(ip=IP, group_id=GROUP, required=False)
    has_review["value"] = False
    _policy()                                                         # kikapcsolt beállításnál szabad


def test_pending_visible_only_to_author_and_review_info(Session):
    pid = _post(Session)
    Svc.submit(ip=IP, user_id=AUTHOR, post_id=pid)
    db_post = importlib.import_module("services.post.utils.get.all").GetAllParameter(ip=IP, post_id=pid)
    assert _code(PostServices._validate_get_access, ip=IP, db_post=db_post, user_id=REVIEWER,
                 requester_group_id=None, user_groups=[], post_id=pid) == 403
    PostServices._validate_get_access(
        ip=IP, db_post=db_post, user_id=AUTHOR, requester_group_id=None, user_groups=[], post_id=pid)
    info = PostServices._review_info(IP, db_post, AUTHOR, pid)
    assert info and info["decision"] == "pending"
    assert PostServices._review_info(IP, db_post, REVIEWER, pid) is None
