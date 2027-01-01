"""
Root (vagy más rendszerszintű) felhasználó létrehozása parancssorból.

Az első admin fiókot nem lehet API-n keresztül létrehozni (a `/v1/user/admin/create`
végponthoz már kell egy jogosult felhasználó), ezért ezt a scriptet a szerveren,
az alkalmazás környezetében (ugyanazokkal az env változókkal) kell futtatni.

Előfeltétel: az alkalmazás legalább egyszer elindult `LOAD_DEFAULT_CONFIG=true`
beállítással, így a migrációk lefutottak és a `root` szerepkör létezik.

Használat (Docker):
    docker compose exec worf_app python scripts/create_root_user.py \\
        --email admin@example.com --full-name "Kovács Anna"

Jelszó nem interaktívan (pl. automatizáláshoz):
    printf '%s' "$ROOT_PASSWORD" | docker compose exec -T worf_app \\
        python scripts/create_root_user.py --email admin@example.com \\
        --full-name "Kovács Anna" --password-stdin
"""
from services.audit import context as audit_context
import argparse
import getpass
import sys
from pathlib import Path
from uuid import UUID

# Az `app/` könyvtár kerüljön a sys.path-ra, hogy a `core`, `services` stb. importálható legyen.
APP_DIR = Path(__file__).resolve().parents[1]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from dotenv import load_dotenv  # noqa: E402

if __name__ == "__main__":
    load_dotenv(APP_DIR.parent / ".env")  # közvetlen futtatáskor; a már beállított változók elsőbbséget élveznek

from fastapi import HTTPException  # noqa: E402

from core import logger  # noqa: E402
from db.session import SessionLocal  # noqa: E402
from models import role_model, user_model  # noqa: E402
from services.auth.auth_utils import PasswordPolicy  # noqa: E402
from services.user.utils.create.user import CreateUser  # noqa: E402
from utils.emailcheck import Emailcheck  # noqa: E402
from utils.fullnamecheck import Fullnamecheck  # noqa: E402

IP = "CLI"


class CliError(Exception):
    """Felhasználónak kiírandó hiba; a script 1-es kóddal lép ki."""


def _role_id(role_name: str) -> UUID:
    with SessionLocal() as session:
        role = session.query(role_model.Role).filter(role_model.Role.name == role_name).first()
        if role is None:
            raise CliError(
                f"A '{role_name}' szerepkör nem létezik. Indítsd el egyszer az alkalmazást "
                "LOAD_DEFAULT_CONFIG=true beállítással, hogy az alapértelmezett szerepkörök létrejöjjenek."
            )
        return role.id


def _email_taken(email: str) -> bool:
    with SessionLocal() as session:
        return session.query(user_model.User).filter(user_model.User.email == email).first() is not None


def _validate(email: str, full_name: str, password: str) -> None:
    # A CreateUser csak általános "Authentication failed." üzenetet ad vissza,
    # ezért a gyakori hibákat itt előre ellenőrizzük, érthető üzenettel.
    if not Emailcheck(email):
        raise CliError(f"Érvénytelen email cím: {email}")
    if not Fullnamecheck(full_name):
        raise CliError(
            "Érvénytelen teljes név: legalább két, nagybetűvel kezdődő szó kell (pl. \"Kovács Anna\")."
        )
    policy_errors = PasswordPolicy(password)
    if policy_errors:
        raise CliError(
            "A jelszó nem felel meg a jelszószabályzatnak "
            "(min. 8 karakter, kis- és nagybetű, szám, szimbólum): " + ", ".join(policy_errors)
        )
    if _email_taken(email):
        raise CliError(f"Ezzel az email címmel már létezik felhasználó: {email}")


def _read_password(from_stdin: bool) -> str:
    if from_stdin:
        return sys.stdin.readline().rstrip("\r\n")
    password = getpass.getpass("Jelszó: ")
    if password != getpass.getpass("Jelszó újra: "):
        raise CliError("A két jelszó nem egyezik.")
    return password


def create_root_user(email: str, full_name: str, password: str, role_name: str = "root") -> dict[str, str | bool]:
    role_id = _role_id(role_name)
    _validate(email=email, full_name=full_name, password=password)
    context = audit_context.begin(None, actor_type="cli")
    try:
        result = CreateUser(
            ip=IP,
            fullname=full_name,
            email=email,
            password=password,
            role_id=role_id,
            is_active=True,
            # Nincs megerősítő email, a CLI-t futtató üzemeltető felel a címért.
            email_verified=True,
        )
    except HTTPException as exc:
        raise CliError(
            f"A felhasználó létrehozása sikertelen ({exc.detail}). Részletek: /var/log/worf/"
        ) from exc
    finally:
        audit_context.end(context)
    logger.auth(IP, {"event": "CreateRootUser"}, "Root szerepkörű felhasználó létrehozva CLI-ből.")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Root szintű Worf felhasználó létrehozása.")
    parser.add_argument("--email", required=True, help="A fiók email címe.")
    parser.add_argument("--full-name", required=True, help='Teljes név, pl. "Kovács Anna".')
    parser.add_argument("--role", default="root", help="Szerepkör neve (alapértelmezett: root).")
    parser.add_argument(
        "--password-stdin",
        action="store_true",
        help="A jelszót a standard inputról olvassa (prompt helyett).",
    )
    args = parser.parse_args(argv)

    try:
        password = _read_password(args.password_stdin)
        result = create_root_user(
            email=args.email, full_name=args.full_name, password=password, role_name=args.role
        )
    except CliError as exc:
        print(f"Hiba: {exc}", file=sys.stderr)
        return 1

    print(f"Felhasználó létrehozva: {args.email} (szerepkör: {args.role}, user_id: {result['user_id']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
