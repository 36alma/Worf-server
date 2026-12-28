"""
Felhasználó-azonosító és a naplóban szereplő álneve közti keresés parancssorból.

A naplóban a felhasználók nem nyers azonosítóval, hanem állandó álnévvel
(`u_<16 hex>`) szerepelnek. A scriptet a szerveren, az alkalmazás környezetében
kell futtatni, mert az álnév a `DATA_ENCRYPTION_KEY`-től függ.

Használat (Docker):
    docker compose exec worf_app python scripts/log_user_alias.py <user_id> \\
        --reason "KA: hozzáférési kérelem"
    docker compose exec worf_app python scripts/log_user_alias.py u_0123456789abcdef \\
        --reason "KA: incidens vizsgálata"

Az első az álnevet írja ki (erre lehet a naplóban keresni), a második a
felhasználó azonosítóját. Már törölt felhasználó álneve nem oldható fel.

Minden keresés AUTH szintű naplóbejegyzést ír (`event=LogUserAliasLookup`), az
indoklás titkosítva kerül bele. Ha a naplózás nem sikerül, nincs eredmény.
"""
import argparse
import sys
from pathlib import Path
from uuid import UUID

# Az `app/` könyvtár kerüljön a sys.path-ra, hogy a `core`, `db` stb. importálható legyen.
APP_DIR = Path(__file__).resolve().parents[1]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from dotenv import load_dotenv  # noqa: E402

if __name__ == "__main__":
    load_dotenv(APP_DIR.parent / ".env")  # közvetlen futtatáskor; a már beállított változók elsőbbséget élveznek

from core.logger import logger, pii, user_alias  # noqa: E402
from db.session import SessionLocal  # noqa: E402
from models import user_model  # noqa: E402


def find_user_id(alias: str) -> UUID | None:
    """Az álnévhez tartozó felhasználó azonosítója, vagy `None`, ha nincs ilyen."""
    with SessionLocal() as session:
        user_id: UUID
        for (user_id,) in session.query(user_model.User.id).yield_per(1000):
            if user_alias(user_id) == alias:
                return user_id
    return None


def _audit(alias: str, direction: str, found: bool, reason: str) -> bool:
    """Naplózza a keresést; `False`, ha a bejegyzés nem jutott el a Lokihoz."""
    logger.auth(
        "CLI",
        {"event": "LogUserAliasLookup", "direction": direction, "user_id": alias, "found": found, "reason": pii(reason)},
        "Naplóbeli felhasználó-álnév keresése CLI-ből.",
    )
    return logger.flush()


def _fail(message: str) -> int:
    print(message, file=sys.stderr)
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Felhasználó-azonosító <-> naplóbeli álnév.")
    parser.add_argument("value", help="Felhasználó UUID vagy `u_` kezdetű álnév.")
    parser.add_argument("--reason", required=True, help="Ki és miért keres (titkosítva a naplóba kerül).")
    args = parser.parse_args(argv)
    value: str = args.value.strip()
    reason: str = args.reason.strip()
    if not reason:
        return _fail("Az indoklás (--reason) nem lehet üres.")

    result: UUID | str | None
    if value.lower().startswith("u_"):
        alias, direction = value.lower(), "alias_to_user"
        result = find_user_id(alias)
    else:
        try:
            alias, direction = user_alias(UUID(value)), "user_to_alias"
        except ValueError:
            return _fail("Érvénytelen azonosító: UUID vagy `u_` kezdetű álnév kell.")
        result = alias

    if not _audit(alias, direction, result is not None, reason):
        return _fail("A keresést nem sikerült naplózni (Loki nem elérhető), ezért nincs eredmény.")
    if result is None:
        return _fail("Nincs ilyen álnevű felhasználó.")
    print(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
