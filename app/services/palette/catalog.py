from collections.abc import Set
from dataclasses import dataclass
from typing import Any, Final, Literal

Action = Literal["create", "modify", "delete", "reference"]


@dataclass(frozen=True)
class PaletteAction:
    action: Action
    title: str
    # A csoportszerepkörnek ezt a jogosultságot kell birtokolnia, hogy az akció
    # egyáltalán megjelenjen a felhasználó menüjében - ugyanaz a jogosultság,
    # amit a mögöttes REST végpont `@RequiredGroupPermissions`-e is kér.
    permission: str


@dataclass(frozen=True)
class PaletteCommand:
    name: str
    title: str
    description: str
    actions: tuple[PaletteAction, ...]


def _command(
    name: str, title: str, noun: str, *, create: str, modify: str, delete: str, read: str,
) -> PaletteCommand:
    return PaletteCommand(
        name=name,
        title=title,
        description=f"{title}: létrehozás, módosítás, törlés vagy hivatkozás rá a szövegben.",
        actions=(
            PaletteAction("create", f"Új {noun} létrehozása", create),
            PaletteAction("modify", f"Meglévő {noun} módosítása", modify),
            PaletteAction("delete", f"Meglévő {noun} törlése", delete),
            PaletteAction("reference", f"Meglévő {noun} beszúrása (hivatkozás)", read),
        ),
    )


# A rich text szerkesztő `/` parancs-rendszerének FIX katalógusa. Csak az itt
# felsorolt parancsok és műveletek léteznek - nincs köze az MCP-eszköztárhoz, az
# nem erre való. Új parancs felvétele = új sor ide (és a frontend menüjébe).
#
# - `create`/`modify`/`delete`: a frontend a szokásos REST végponttal végzi el
#   (saját jogosultság-ellenőrzéssel); csak a `create` szúr be chipet.
# - `reference`: meglévő elemre hivatkozó chip beszúrása; a felhasználó a chipre
#   kattintva megnyitja az elemet.
COMMANDS: Final[tuple[PaletteCommand, ...]] = (
    _command(
        "task", "Feladat", "feladat",
        create="group.task.create", modify="group.task.modify",
        delete="group.task.delete", read="group.task.read",
    ),
    # A naptáresemény létrehozása/módosítása/törlése egyetlen jogosultság
    # (`group.calendar.event.write`) mögött van.
    _command(
        "event", "Esemény", "esemény",
        create="group.calendar.event.write", modify="group.calendar.event.write",
        delete="group.calendar.event.write", read="group.calendar.event.read",
    ),
    _command(
        "post", "Poszt", "poszt",
        create="group.post.create", modify="group.post.modify",
        delete="group.post.delete", read="group.post.read",
    ),
    _command(
        "minutes", "Jegyzőkönyv", "jegyzőkönyv",
        create="group.minutes.create", modify="group.minutes.modify",
        delete="group.minutes.delete", read="group.minutes.read",
    ),
    # A fájl módosítása/törlése ténylegesen fájlonkénti jogkör (tulajdonos/megosztás),
    # nem csoportjogosultság - itt a csoport írási oldali jogosultsága (`group.file.upload`)
    # a menü-szintű közelítés; a végleges döntést a fájl-végpont hozza meg.
    _command(
        "file", "Fájl", "fájl",
        create="group.file.upload", modify="group.file.upload",
        delete="group.file.upload", read="group.file.read",
    ),
)

# A chipként (`<span data-command-type=... data-command-id=...>`) menthető és
# kinyerhető entitástípusok - a `reference` műveletet támogató parancsok nevei.
# Jogosultság-független: a szanitizáló és a kinyerő is ezt használja.
REFERENCE_TYPES: Final[frozenset[str]] = frozenset(
    command.name
    for command in COMMANDS
    if any(action.action == "reference" for action in command.actions)
)


def list_commands(permissions: Set[str]) -> list[dict[str, Any]]:
    """A `/` parancsmenü katalógusa a felhasználó (csoportszerepkörének)
    jogosultságaira szűrve: csak azok az akciók szerepelnek, amikhez van joga,
    és az a parancs, amelyiknek egyetlen akciója sincs, kimarad. A jogosultság
    neve nem kerül a válaszba."""
    catalog: list[dict[str, Any]] = []
    for command in COMMANDS:
        allowed = [action for action in command.actions if action.permission in permissions]
        if not allowed:
            continue
        catalog.append({
            "name": command.name,
            "title": command.title,
            "description": command.description,
            "actions": [{"action": action.action, "title": action.title} for action in allowed],
        })
    return catalog
