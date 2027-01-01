"""Consent oldal: a kért scope-ok csoportosítása és magyar megnevezése.

Csak megjelenítés — az engedélyezendő scope-halmaz a pending kérésben (Redis) él, ezt a
modul nem módosítja. A scope-vocabulárium a permissions táblából jön (lásd
`scopes.get_supported_scopes`), így egy MCP-kliens akár az összes (60+) jogosultságot
kérheti; ezeket itt témakörönként csoportosítjuk. Amihez nincs megnevezés, az a nyers
azonosítóval, az előtagjáról elnevezett csoportban jelenik meg.
"""
from pydantic import BaseModel


class ScopeItem(BaseModel):
    scope: str
    # Rövid magyar leírás; ismeretlen scope-nál maga a nyers azonosító.
    label: str


class ScopeGroup(BaseModel):
    key: str
    title: str
    scopes: list[ScopeItem]


# A pont nélküli (OIDC/általános) scope-ok csoportja.
_BASE_GROUP = "base"

# Csoportok a megjelenítés sorrendjében. Kulcs: scope-előtag (egy vagy két szegmens).
_GROUP_TITLES: dict[str, str] = {
    _BASE_GROUP: "Fiók és bejelentkezés",
    "user": "Felhasználók",
    "group": "Csoportok",
    "post": "Bejegyzések",
    "global.calendar": "Naptár",
    "file": "Fájlok",
    "notification": "Értesítések",
    "role": "Szerepkörök",
    "oauth": "OAuth-kliensek",
}

# Azonos témájú, de eltérő előtagú scope-ok összevonása egy csoportba.
_PREFIX_ALIASES: dict[str, str] = {"files": "file"}

_LABELS: dict[str, str] = {
    "openid": "Alap személyazonosság",
    "profile": "Profiladatok (név, avatar)",
    "email": "E-mail cím",
    "offline_access": "Tartós hozzáférés bejelentkezés nélkül is (refresh token)",
    "read": "Olvasási hozzáférés",
    "write": "Írási hozzáférés",

    "user.get.prealluser": "Felhasználók listázása (alapadatok)",
    "user.get.edit.admin.userprofil": "Felhasználói profil megtekintése (admin)",
    "user.post.edit.admin.userprofil": "Felhasználói profil szerkesztése (admin)",
    "user.post.create.admin.user": "Felhasználó létrehozása (admin)",
    "user.post.post.userprofil": "Saját profil szerkesztése",
    "user.delete.user": "Felhasználó törlése",
    "system.root.access": "Root szintű hozzáférés",
    "audit.read.own": "Saját naplóesemények megtekintése",
    "security.account.manage": "Fiókok zárolása és feloldása",
    "security.ip.manage": "IP-címek tiltása és feloldása",
    "security.session.view": "Mások munkameneteinek megtekintése",
    "security.session.revoke": "Mások kiléptetése",
    "security.mfa.disable": "Mások 2FA-jának kikapcsolása",

    "group.get.user": "Saját csoportjaid lekérdezése",
    "group.get.all.group": "Összes csoport lekérdezése",
    "group.get.group": "Csoport adatainak lekérdezése",
    "group.create": "Csoport létrehozása",
    "group.delete.group": "Csoport törlése",
    "group.modify.base": "Csoport alapadatainak módosítása",
    "group.create.add.usertogroup": "Tag hozzáadása csoporthoz",
    "group.delete.remove.userfromgroup": "Tag eltávolítása csoportból",
    "group.get.users.admin.panel": "Csoporttagok lekérdezése (admin)",
    "group.get.users.notingroup.admin.panel": "Csoporton kívüli felhasználók lekérdezése (admin)",
    "group.admin.role.management": "Csoport szerepkörök és jogok kezelése (admin)",

    "post.create.global": "Bejegyzés létrehozása",
    "post.get.global": "Bejegyzések olvasása",
    "post.modify.global": "Bejegyzés módosítása",
    "post.delete.global": "Bejegyzés törlése",
    "post.restore.global": "Bejegyzés visszaállítása a kukából",
    "post.purge.global": "Bejegyzés végleges törlése a kukából",
    "post.tag.manage.global": "Bejegyzés-címkék kezelése",
    "post.comment.create.global": "Hozzászólás és reakció bejegyzéshez",
    "post.comment.delete.other.global": "Más hozzászólásának törlése",
    "post.review.global": "Bejegyzések jóváhagyása és elutasítása",
    "post.pin.global": "Bejegyzés kitűzése",
    "post.modify.other.global": "Más felhasználó bejegyzésének módosítása",
    "post.delete.other.global": "Más felhasználó bejegyzésének törlése",
    "post.category.create.global": "Bejegyzés-kategória létrehozása",
    "post.category.get.global": "Bejegyzés-kategóriák lekérdezése",
    "post.category.modify.global": "Bejegyzés-kategória módosítása",
    "post.category.delete.global": "Bejegyzés-kategória törlése",

    "global.calendar.event.create": "Naptáresemény létrehozása",
    "global.calendar.event.modify": "Naptáresemény módosítása",
    "global.calendar.event.delete": "Naptáresemény törlése",

    "file.upload.global": "Fájl feltöltése",
    "files.read": "Fájlok listázása és megtekintése",
    "files.write": "Fájlok törlése",
    "files.share": "Fájlmegosztások létrehozása és visszavonása",
    "files.storage.limit.user.set": "Felhasználói tárhelykorlát beállítása (admin)",
    "files.storage.limit.group.set": "Csoport tárhelykorlát beállítása (admin)",

    "notification.read": "Értesítések és értesítési beállítások olvasása",
    "notification.modify": "Értesítések kezelése (olvasott, archivált, törlés)",
    "notification.action": "Értesítésekből indítható műveletek végrehajtása",

    "role.get.all.role": "Szerepkörök lekérdezése",

    "oauth.client.list.admin": "OAuth-kliensek listázása (admin)",
    "oauth.client.revoke.admin": "OAuth-kliens visszavonása (admin)",
    "oauth.cimd.deny.admin": "Kliens-URL tiltása és feloldása (admin)",
}


def _group_key(scope: str) -> str:
    parts = scope.split(".")
    if len(parts) == 1:
        return _BASE_GROUP
    two_segments = ".".join(parts[:2])
    if two_segments in _GROUP_TITLES:
        return two_segments
    return _PREFIX_ALIASES.get(parts[0], parts[0])


def _group_order(key: str) -> tuple[int, str]:
    order = list(_GROUP_TITLES)
    return (order.index(key) if key in _GROUP_TITLES else len(order), key)


def group_scopes(scopes: list[str]) -> list[ScopeGroup]:
    """A scope-ok témakörönként: ismert csoportok rögzített sorrendben, utánuk az
    ismeretlen előtagúak ábécérendben. Csoporton belül a kért sorrend marad."""
    grouped: dict[str, list[ScopeItem]] = {}
    for scope in scopes:
        grouped.setdefault(_group_key(scope), []).append(
            ScopeItem(scope=scope, label=_LABELS.get(scope, scope)))
    return [ScopeGroup(key=key, title=_GROUP_TITLES.get(key, key.capitalize()), scopes=items)
            for key, items in sorted(grouped.items(), key=lambda kv: _group_order(kv[0]))]
