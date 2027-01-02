"""Admin fiókmódosítás és nyílt IP-k: az admin ne tudjon fiókot átvenni, IP ne kerüljön a fájlnaplóba."""
import datetime
import importlib
import types
import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from conftest import _prepare_env

_prepare_env()

core = importlib.import_module("core")
user_model = importlib.import_module("models.user.user_model")
role_model = importlib.import_module("models.permissions.role_model")
schemas = importlib.import_module("schemas.IN")
user_service = importlib.import_module("services.user.user")
guard_mod = importlib.import_module("services.user.admin_guard")
modify_mod = importlib.import_module("services.user.utils.modify.user")
role_id_mod = importlib.import_module("services.user.utils.get.user_role_id")
role_name_mod = importlib.import_module("services.user.utils.get.user_role_name")
audit_model = importlib.import_module("models.files.files_audit_logs")
audit_meta = importlib.import_module("models.files.files_audit_metadata")
audit_service = importlib.import_module("services.files.audit_service")
UserID = user_service.UserID

coverage_mod = importlib.import_module("services.permissions.coverage")
link_conf = importlib.import_module("conf.default.link")
permission_model = importlib.import_module("models.permissions.permission_model")
permission_tags = importlib.import_module("models.permissions.permission_tags_model")
role_permission_model = importlib.import_module("models.permissions.role_permission_model")
token_model = importlib.import_module("models.auth.forget_password_tokens_model")
forget_mod = importlib.import_module("services.auth.forget_password.forget_password")
reset_mod = importlib.import_module("services.auth.reset_password.reset_password")
confirm_mod = importlib.import_module("services.auth.owner_confirmation")
login_mod = importlib.import_module("services.auth.login.login")
oauth_auth = importlib.import_module("services.oauth.authenticate")
protection = importlib.import_module("services.security.protection")
locked_users_model = importlib.import_module("models.security.locked_users_model")
backup_model = importlib.import_module("models.auth.totp_backup_codes_model")
revert_model = importlib.import_module("models.auth.email_change_reverts_model")

IP = "203.0.113.5"
ADMIN_PASSWORD = "Admin-adta-Jelszo1!"
SEEDED_LINKS = link_conf.DefaultLinkRolePermissionConfig().link


def _seed_roles(factory) -> dict[str, uuid.UUID]:
    """Az alapértelmezett szerepkörök és jogosultságaik a teszt adatbázisban."""
    roles: dict[str, uuid.UUID] = {}
    with factory() as session:
        for name in ("root", "admin", "leader", "user"):
            role = role_model.Role(name=name)
            session.add(role)
            session.flush()
            roles[name] = role.id
        permissions: dict[str, uuid.UUID] = {}
        for link in SEEDED_LINKS:
            if link.permission_name not in permissions:
                permission = permission_model.Permission(name=link.permission_name)
                session.add(permission)
                session.flush()
                permissions[link.permission_name] = permission.id
        for role_name, permission_name in {(link.role_name, link.permission_name) for link in SEEDED_LINKS}:
            session.add(role_permission_model.RolePermission(
                role_id=roles[role_name], permission_id=permissions[permission_name]))
        session.commit()
    return roles


@pytest.fixture()
def env(monkeypatch):
    engine = create_engine("sqlite://")
    for model in (role_model.Role, user_model.User, audit_model.FileAuditLog, audit_meta.FileAuditMetadata,
                  permission_tags.PermissionTagModel, permission_model.Permission,
                  role_permission_model.RolePermission, token_model.ForgetPasswordToken,
                  locked_users_model.LockedUsers, backup_model.TotpBackupCode, revert_model.EmailChangeRevert):
        model.__table__.create(engine)
    factory = sessionmaker(bind=engine)
    for module in (guard_mod, modify_mod, role_id_mod, role_name_mod, audit_service, coverage_mod,
                   forget_mod, login_mod, oauth_auth, protection):
        monkeypatch.setattr(module, "SessionLocal", factory)

    sent: list[tuple[str, str]] = []
    revoked: list[uuid.UUID] = []

    class _Notifiers:
        def __init__(self, ip, types, message_obj):
            self.message = message_obj

        async def __call__(self):
            with factory() as session:
                address = session.get(user_model.User, self.message.receiver_user_id).email
            sent.append((address, self.message.change))

    class _Mail:
        def __init__(self, ip, types, message_obj):
            self.message = message_obj

        async def __call__(self):
            with factory() as session:
                reset_links.append(session.get(user_model.User, self.message.receiver_user_id).email)

    reset_links: list[str] = []
    monkeypatch.setattr(forget_mod, "Notifiers", _Mail)
    monkeypatch.setattr(core.config, "MAIL_ENABLED", True)
    monkeypatch.setattr(user_service, "revoke_user_sessions", lambda ip, user_id: revoked.append(user_id))
    monkeypatch.setattr(user_service, "CheckRoleExits", lambda **kw: True)
    monkeypatch.setattr(guard_mod, "Notifiers", _Notifiers)
    monkeypatch.setattr(guard_mod, "revoke_user_sessions", lambda ip, user_id: revoked.append(user_id))
    monkeypatch.setattr(user_service, "CheckUserIdExists", lambda **kw: True)
    monkeypatch.setattr(user_service, "AccessTokenUserID", lambda ip, access_token: uuid.UUID(access_token))
    totp_checks: list[str] = []
    monkeypatch.setattr(guard_mod, "require_fresh_totp", lambda ip, actor_id, code: totp_checks.append(code))

    roles = _seed_roles(factory)

    def add_user(role: str, mfa: bool = False) -> uuid.UUID:
        name = f"u{uuid.uuid4().hex}"
        with factory() as session:
            user = user_model.User(
                username=name, email=f"{name}@example.com", password="x", role_id=roles[role],
                is_2fa_enable=mfa, totp_type=user_model.Totp_Type.TOTP if mfa else None,
                totp_secret="titok" if mfa else None)
            session.add(user)
            session.commit()
            return user.id

    def get(user_id):
        with factory() as session:
            return session.get(user_model.User, user_id)

    def edit(actor, target, **fields):
        fields.setdefault("totp", "123456")
        request = schemas.UserEditProfileAdmin(Bearer=str(actor), user_id=UserID().encode(user_id=target), **fields)
        return user_service.User.postadminedituserprofil(ip=IP, user=request)

    yield types.SimpleNamespace(add_user=add_user, get=get, edit=edit, sent=sent, revoked=revoked, factory=factory,
                                roles=roles, reset_links=reset_links, totp_checks=totp_checks)
    engine.dispose()


def _denied(call):
    with pytest.raises(HTTPException) as error:
        call()
    assert error.value.status_code == 403


def test_admin_disable_removes_secret_revokes_sessions_and_notifies(env):
    admin, target = env.add_user("admin"), env.add_user("user", mfa=True)
    env.edit(admin, target, is_2fa_enable=False)
    user = env.get(target)
    assert (user.is_2fa_enable, user.totp_type, user.totp_secret) == (False, None, None)
    assert user.mfa_disabled_by_admin_at is not None
    assert env.revoked == [target]
    assert env.sent == [(user.email, "Egy rendszergazda kikapcsolta a fiókod kétfaktoros hitelesítését.")]


def test_disabling_2fa_needs_a_fresh_code(env):
    admin, target = env.add_user("admin"), env.add_user("user", mfa=True)
    _denied(lambda: env.edit(admin, target, is_2fa_enable=False, totp=None))
    assert env.get(target).is_2fa_enable is True and env.totp_checks == []
    env.edit(admin, target, is_2fa_enable=False, totp="654321")
    assert env.totp_checks == ["654321"]


def test_admin_cannot_enable_2fa_or_change_its_type(env):
    admin, target = env.add_user("admin"), env.add_user("user")
    result = env.edit(admin, target, is_2fa_enable=True, totp_type="totp")
    user = env.get(target)
    assert (user.is_2fa_enable, user.totp_type) == (False, None)
    assert len(result) == 2


@pytest.mark.parametrize("role", ["root", "admin"])
def test_only_root_disables_2fa_of_privileged_account(env, role):
    admin, root, target = env.add_user("admin"), env.add_user("root"), env.add_user(role, mfa=True)
    _denied(lambda: env.edit(admin, target, is_2fa_enable=False, full_name="Uj Nev"))
    assert env.get(target).is_2fa_enable is True
    assert env.get(target).full_name != "Uj Nev"
    env.edit(root, target, is_2fa_enable=False)
    assert env.get(target).is_2fa_enable is False


def test_disable_and_email_change_in_one_request_is_rejected(env):
    admin, target = env.add_user("admin"), env.add_user("user", mfa=True)
    before = env.get(target).email
    _denied(lambda: env.edit(admin, target, is_2fa_enable=False, email="tamado@example.com"))
    user = env.get(target)
    assert (user.email, user.is_2fa_enable) == (before, True)
    assert env.sent == []


def test_email_is_locked_for_72_hours_after_admin_disable(env):
    admin, target = env.add_user("admin"), env.add_user("user", mfa=True)
    env.edit(admin, target, is_2fa_enable=False)
    before = env.get(target).email
    _denied(lambda: env.edit(admin, target, email="tamado@example.com"))
    # a felhasználó saját ága is ugyanazon a ModifyUser-en megy át
    _denied(lambda: modify_mod.ModifyUser(ip=IP, user_id=target, email="tamado@example.com"))
    assert env.get(target).email == before

    with env.factory() as session:
        session.get(user_model.User, target).mfa_disabled_by_admin_at = (
            datetime.datetime.now(core.config.Timezone_OBJ) - datetime.timedelta(hours=73))
        session.commit()
    # az idő letelte még nem elég: a tulajdonosnak is meg kell erősítenie a fiókot
    _denied(lambda: env.edit(admin, target, email="uj@example.com"))
    with env.factory() as session:
        session.get(user_model.User, target).owner_confirmation_required_at = None
        session.commit()
    env.edit(admin, target, email="uj@example.com")
    assert env.get(target).email == "uj@example.com"


def test_email_change_notifies_the_old_address(env):
    admin, target = env.add_user("admin"), env.add_user("user")
    before = env.get(target).email
    env.edit(admin, target, email="uj@example.com")
    assert [address for address, _ in env.sent] == [before]


def test_resending_unchanged_profile_changes_nothing(env):
    admin, target = env.add_user("admin"), env.add_user("user", mfa=True)
    env.edit(admin, target, email=env.get(target).email, is_2fa_enable=True, totp_type="totp")
    assert env.sent == [] and env.revoked == []


def _role(env, name):
    return user_service.RoleID().encode(env.roles[name])


def test_root_covers_every_default_role_and_only_root_has_the_root_permission():
    by_role: dict[str, set[str]] = {}
    for link in SEEDED_LINKS:
        by_role.setdefault(link.role_name, set()).add(link.permission_name)
    assert by_role["root"] > by_role["admin"] > by_role["leader"] >= by_role["user"]
    holders = [name for name, own in by_role.items() if coverage_mod.ROOT_PERMISSION in own]
    assert holders == ["root"]


@pytest.mark.parametrize("fields", [
    {"password": ADMIN_PASSWORD}, {"email": "tamado@example.com"}, {"is_active": False},
    {"full_name": "Uj Nev"},
])
def test_admin_cannot_touch_an_account_with_more_permissions(env, fields):
    admin, root = env.add_user("admin"), env.add_user("root")
    before = env.get(root)
    _denied(lambda: env.edit(admin, root, **fields))
    after = env.get(root)
    assert (after.email, after.password, after.is_active, after.full_name) == (
        before.email, before.password, before.is_active, before.full_name)


def test_only_someone_holding_every_permission_of_a_role_can_grant_it(env):
    admin, root, target = env.add_user("admin"), env.add_user("root"), env.add_user("user")
    _denied(lambda: env.edit(admin, target, role_id=_role(env, "root")))
    _denied(lambda: env.edit(admin, admin, role_id=_role(env, "root")))
    assert env.get(target).role_id == env.roles["user"]
    env.edit(root, target, role_id=_role(env, "root"))
    assert env.get(target).role_id == env.roles["root"]


def test_create_and_delete_respect_permission_coverage(env, monkeypatch):
    admin, root = env.add_user("admin"), env.add_user("root")
    created, deleted = [], []
    monkeypatch.setattr(user_service, "CreateUserUtils", lambda **kw: created.append(kw))
    monkeypatch.setattr(user_service, "DeleteUserUtils", lambda ip, user_id: deleted.append(user_id))
    request = schemas.CreateUserAdmin(
        Bearer=str(admin), full_name="Uj Root", email="uj@example.com", password=ADMIN_PASSWORD,
        role_id=_role(env, "root"))
    _denied(lambda: user_service.User.createuseradmin(ip=IP, user=request))
    delete = schemas.DeleteUser(Bearer=str(admin), user_id=UserID().encode(user_id=root))
    _denied(lambda: user_service.User.deleteuser(ip=IP, user=delete))
    assert created == [] and deleted == []


def _native_login(env, user_id, password):
    request = schemas.UserLogin.model_construct(email=env.get(user_id).email, password=password)
    return login_mod.Auth_Login(ip=IP, user=request)()


def test_admin_password_change_locks_the_account_until_the_mail_link_is_used(env, monkeypatch):
    admin, target = env.add_user("admin"), env.add_user("user")
    env.edit(admin, target, password=ADMIN_PASSWORD)
    assert env.get(target).owner_confirmation_required_at is not None
    assert env.revoked == [target]
    assert [address for address, _ in env.sent] == [env.get(target).email]

    _denied(lambda: _native_login(env, target, ADMIN_PASSWORD))
    result = oauth_auth.authenticate_credentials(IP, env.get(target).email, ADMIN_PASSWORD)
    assert result.owner_confirmation_required is True
    assert env.reset_links == [env.get(target).email] * 2
    # amíg zárolt, az admin az e-mail-címet sem írhatja át
    _denied(lambda: env.edit(admin, target, email="tamado@example.com"))

    monkeypatch.setattr(reset_mod, "SessionLocal", env.factory)
    monkeypatch.setattr(reset_mod, "ResetPasswordTokenCheck", lambda ip, reset_token, return_user_id: target)
    monkeypatch.setattr(reset_mod, "revoke_user_sessions", lambda ip, user_id: None)
    monkeypatch.setattr(core.config, "MAIL_ENABLED", False)
    with env.factory() as session:
        session.add(token_model.ForgetPasswordToken(
            user_id=target, token=reset_mod.SHACreate("t"),
            expires_at=datetime.datetime.now(core.config.Timezone_OBJ) + datetime.timedelta(minutes=5)))
        session.commit()
    new = "Sajat-uj-Jelszo2!"
    request = schemas.UserResetPassword(reset_token="t", newpassword=new, newpassword_rep=new)
    reset_mod.Auth_Reset_Password_Class(ip=IP, user=request, reset_token="t")()
    assert env.get(target).owner_confirmation_required_at is None


def test_wrong_password_sends_no_confirmation_mail(env):
    admin, target = env.add_user("admin"), env.add_user("user")
    env.edit(admin, target, password=ADMIN_PASSWORD)
    with pytest.raises(HTTPException):
        _native_login(env, target, "rossz-Jelszo3!")
    assert env.reset_links == []


def test_password_and_email_in_one_request_is_rejected(env):
    admin, target = env.add_user("admin"), env.add_user("user")
    before = env.get(target)
    _denied(lambda: env.edit(admin, target, email="tamado@example.com", password=ADMIN_PASSWORD))
    assert (env.get(target).email, env.get(target).password) == (before.email, before.password)


def test_after_admin_email_change_the_new_address_cannot_take_over_for_72_hours(env):
    admin, target = env.add_user("admin"), env.add_user("user", mfa=True)
    env.edit(admin, target, email="uj@example.com")
    _denied(lambda: env.edit(admin, target, password=ADMIN_PASSWORD))
    _denied(lambda: env.edit(admin, target, is_2fa_enable=False))
    _denied(lambda: env.edit(admin, target, email="megint@example.com"))
    forgot = schemas.UserForgetPassword.model_construct(email="uj@example.com")
    assert "Ha a megadott email" in forget_mod.Auth_Forget_Password(ip=IP, user=forgot)()["message"]
    assert env.reset_links == []

    with env.factory() as session:
        session.get(user_model.User, target).admin_email_changed_at = (
            datetime.datetime.now(core.config.Timezone_OBJ) - datetime.timedelta(hours=73))
        session.commit()
    forget_mod.Auth_Forget_Password(ip=IP, user=forgot)()
    assert env.reset_links == ["uj@example.com"]
    env.edit(admin, target, password=ADMIN_PASSWORD)


def test_file_audit_log_does_not_store_ip(env):
    entry = audit_service.FileAuditService.log_action(
        user_id=uuid.uuid4(), file_id=uuid.uuid4(), action="share_link_access", ip_address=IP)
    assert entry.ip_address is None


@pytest.mark.parametrize("change", [
    {"is_2fa_enable": False}, {"password": ADMIN_PASSWORD}, {"email": "sajat.uj@example.com"}])
def test_admin_route_is_no_shortcut_for_the_own_account(env, change):
    # a saját profil jelszót és kódot kér; elutasításkor semmi nem változik, zár sem kerül a fiókra
    admin = env.add_user("admin", mfa=True)
    before = (env.get(admin).password, env.get(admin).email)
    _denied(lambda: env.edit(admin, admin, **change))
    user = env.get(admin)
    assert (user.password, user.email) == before
    assert (user.is_2fa_enable, user.owner_confirmation_required_at) == (True, None)
