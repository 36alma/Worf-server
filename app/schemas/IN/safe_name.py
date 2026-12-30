import re
import unicodedata

_NAME_RE = re.compile(r'^[a-zA-Z0-9áéíóöőúüűÁÉÍÓÖŐÚÜŰ._\-\s()]+$')


def validate_safe_name(v: str, label: str) -> str:
    """Fájl- és mappanevek közös ellenőrzése; a `label` a hibaüzenet eleje."""
    # A macOS kliensek az ékezetes betűket bontott (NFD) formában is küldhetik.
    v = unicodedata.normalize("NFC", v)
    if not v or len(v) > 255:
        raise ValueError(f'{label} must be 1-255 characters')
    if '..' in v or '/' in v or '\\' in v:
        raise ValueError(f'{label} contains invalid path characters')
    if not _NAME_RE.match(v):
        raise ValueError(f'{label} contains invalid characters')
    return v.strip()
