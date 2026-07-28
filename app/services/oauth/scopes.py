"""A támogatott OAuth scope-ok = a meglévő pontozott permission-nevek (a metaadathoz/DCR-hez)."""
from __future__ import annotations

from db.session import SessionLocal
from models import permission_model


def get_supported_scopes() -> list[str]:
    """A permissions táblából a scope-vocabulárium. Hiba esetén üres lista (a metaadat
    végpont ne bukjon el)."""
    try:
        with SessionLocal() as session:
            rows = session.query(permission_model.Permission.name).order_by(
                permission_model.Permission.name).all()
            return [r[0] for r in rows]
    except Exception:  # noqa: BLE001 - a discovery végpont legyen ellenálló
        return []
