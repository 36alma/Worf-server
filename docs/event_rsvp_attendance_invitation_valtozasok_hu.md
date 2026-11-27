# Esemény RSVP, jelenlét-igazolás és felkérés — implementációs összefoglaló

> Handoff dokumentum. Ez a funkció a `group_calendar_event` táblára épül, és három, egymástól permission-szinten elválasztott képességet ad hozzá: **RSVP** (saját válasz egy eseményre), **jelenlét-igazolás** (utólagos, magasabb jogú megerősítés arról, hogy valaki ténylegesen ott volt), és **felkérés** (egy tag meghívása egy eseményre). A branch neve: `Sprint` (ne tévesszen meg — a branch egy másik, párhuzamosan futó, ezzel a funkcióval nem összefüggő Sprint feature-t is tartalmaz, ld. 13. pont).

## 1. Scope és design döntések

- **v1: csak `SINGLE` típusú eseményekhez érhető el.** A `group_calendar_event.kind` mező `SINGLE`/`SERIES`/`EXCEPTION` lehet, de a backendben jelenleg **nincs RRULE-kiszámító szolgáltatás** (a `python-dateutil` sincs a `requirements.txt`-ben), tehát egy `SERIES` esemény konkrét előfordulásainak nincs stabil, szerveroldalon ellenőrizhető azonosítója. Emiatt a `occurrence_at` mező **szándékosan nincs** a táblákban — ha később kell SERIES-támogatás, az egy külön migráció + occurrence-kiszámító szolgáltatás építését igényli előbb.
- **Értesítések nincsenek bekötve.** A `services/notifiers/` réteget (Mail/Push/Telegram) ez a kör szándékosan nem érinti — külön feladat.
- **A `services/group/utils/` struktúra korrekciója.** Az eredeti terv `services/group/utils/calendar/event/rsvp/...` típusú, domain szerint beágyazott mappákat javasolt. A valós, már használt konvenció ettől eltér: lapos, művelet szerinti mappák (`create/`, `get/`, `modify/`, `delete/`), és a `get/` alatt csak a `calendar/event/<mező>.py` granularitású, egy-mezős getterek vannak (ezeket kizárólag az értesítési helperek használják). Mivel itt nincs értesítés, **listalekérdezés nem kapott külön `get/` util osztályt** — a facade (`group.py`) közvetlenül lekérdez, pontosan úgy, ahogy a meglévő `getgroupcalendarevent` teszi.
- **`Leader`-only jogosultság-öröklés.** A projektben nincs alapértelmezett "sima tag" szerepkör — minden csoport csak `Leader` szerepkört kap automatikusan (`conf/default/group_role.py`), és **minden** meglévő jogosultság (beleértve a `group.calendar.event.read/write`-ot is) csak a Leadernek jár alapból (`conf/default/group_link.py`). Az új 4 jogosultság ugyanezt a mintát követi — ha egy csoportban a sima tagoknak is RSVP-jogot akarnak adni, azt a csoport adminjának kell explicit módon egy másik szerepkörhöz rendelnie.

## 2. Adatmodell — 4 új tábla

Fájlok: `app/models/calendar/event_rsvp_model.py`, `event_attendance_model.py`, `event_invitation_model.py`, `event_attendance_audit_model.py`.

### `event_rsvp`
| mező | típus | megjegyzés |
|---|---|---|
| `id` | UUID (uuid7) | PK |
| `event_id` | UUID | FK → `group_calendar_event.id`, CASCADE |
| `user_id` | UUID | FK → `users.id`, CASCADE |
| `status` | String(10) | `GOING` / `NOT_GOING` / `MAYBE` (CheckConstraint) |
| `responded_at` | DateTime(tz) | `func.now()` |
| `modified_at` | DateTime(tz), nullable | |

`UniqueConstraint(event_id, user_id)` — **upsert** szemantika: egy user egy eseményhez csak egy aktuális RSVP-t tarthat.

### `event_attendance`
| mező | típus | megjegyzés |
|---|---|---|
| `id` | UUID (uuid7) | PK |
| `event_id` | UUID | FK → `group_calendar_event.id`, CASCADE |
| `user_id` | UUID | FK → `users.id`, CASCADE — akiről a rekord szól |
| `attended` | Boolean | ott volt-e ténylegesen |
| `source` | String(20) | jelenleg csak `'MANUAL'` (CheckConstraint, bővíthető) |
| `marked_by_user_id` | UUID | FK → `users.id` — ki jelölte |
| `note` | String, nullable | |
| `created_at` / `modified_at` | DateTime(tz) | |

`UniqueConstraint(event_id, user_id)` — upsert, a *változás történetét* külön audit tábla viszi.

### `event_invitation`
| mező | típus | megjegyzés |
|---|---|---|
| `id` | UUID (uuid7) | PK |
| `event_id` | UUID | FK → `group_calendar_event.id`, CASCADE |
| `invited_user_id` | UUID | FK → `users.id`, CASCADE |
| `invited_by_user_id` | UUID | FK → `users.id`, CASCADE |
| `status` | String(10) | `PENDING` / `ACCEPTED` / `DECLINED` (CheckConstraint) |
| `created_at` / `responded_at` | DateTime(tz) | |

`UniqueConstraint(event_id, invited_user_id)` — egy adott (event, invited_user) párra csak egy aktív (`PENDING`/`ACCEPTED`) felkérés lehet, duplikáció `409`-et dob.

### `event_attendance_audit` — append-only napló
| mező | típus | megjegyzés |
|---|---|---|
| `id` | UUID (uuid7) | PK |
| `event_attendance_id` | UUID | FK → `event_attendance.id`, CASCADE |
| `previous_attended` | Boolean, nullable | `NULL` = első jelölés |
| `new_attended` | Boolean | |
| `changed_by_user_id` | UUID | FK → `users.id` |
| `changed_at` | DateTime(tz) | `func.now()` |
| `ip` | String | |

Sose módosul, csak új sor kerül bele minden jelenlét-változáskor.

## 3. Migráció

`app/alembic/versions/04cd0c8f1a92_add_event_rsvp_attendance_invitation.py`
`down_revision = "27edacde0bec"` (a `task_sprint` migráció, ami ezen a branchen jelenleg a HEAD). Feltétel nélküli `op.create_table`/`op.drop_table` — a projekt meglévő stílusát követi (nincs defenzív `existing_tables` ellenőrzés, mert az feleslegesen növelte a flake8 cyclomatic complexity-t 10 fölé).

## 4. Jogosultságok

`app/conf/default/group_permission.py` (`DefaultGroupPermission.link`) — 4 új sor a `group.calendar.event.write` után:

- `group.calendar.event.rsvp` — saját RSVP válasz adása/lekérdezése esemányre
- `group.calendar.event.invite` — más tag felkérése eseményre
- `group.calendar.event.attendance.read` — esemény jelenléti listájának olvasása
- `group.calendar.event.attendance.mark` — tényleges jelenlét (utólagos) jelölése

`app/conf/default/group_link.py` (`DefaultGroupLinkPermission.link`) — mind a 4 hozzárendelve a `Leader` szerepkörhöz, ugyanott, ahol a meglévő calendar-jogosultságok vannak.

## 5. Service réteg

```
app/services/group/utils/create/
    event_rsvp.py         # SetEventRsvp        — upsert (event_id, user_id) -> status
    event_attendance.py   # MarkEventAttendance  — upsert + audit-sor egy tranzakcióban
    event_invitation.py   # CreateEventInvitation — duplikáció-ellenőrzéssel
app/services/group/utils/modify/
    event_invitation.py   # RespondEventInvitation — csak PENDING-re hívható, (event_id, invited_user_id) alapján keres
```

Mindegyik a meglévő `__new__`-alapú "factory osztály" mintát követi (`CreateGroupCalendarEvent` stílus): `with SessionLocal() as session: with session.begin(): ...`, `IntegrityError` → `DatabaseRecordError`, `SQLAlchemyError` → `DatabaseError`, domain-hibák `ValidationError`/`BusinessRuleError`/`RecordNotFoundError`-ral.

**Fontos:** `RespondEventInvitation` maga **nem** hoz létre RSVP sort elfogadáskor — ez tudatos döntés, a két domain (felkérés ↔ RSVP) összefonása a facade-ban történik (ld. 6. pont), hogy a service-osztályok egy-táblás felelősségűek maradjanak.

Exportok bővítve: `services/group/utils/create/__init__.py`, `services/group/utils/modify/__init__.py`.

## 6. Facade — `app/services/group/group.py`

Új helperek:
- `_ensure_group_calendar_event_belongs_to_group(ip, group_id, group_calendar_event_id)` — join `GroupCalendarEvent` → `GroupCalendar`, visszaadja a betöltött eseményt. **Fontos implementációs részlet:** a visszaadott objektumot `Session.expunge()`-dzsel kell leválasztani a session-ről *mielőtt* a `with Session.begin()` blokk kilép, különben a hívó a lezárt session után `DetachedInstanceError`-t kap, amint hozzáfér egy attribútumhoz (pl. `.kind`) — ez egy valódi hiba volt, amit menet közben találtunk és javítottunk.
- `_ensure_event_is_single_kind(ip, db_event)` — `BusinessRuleError` (409), ha nem `SINGLE`.
- `_ensure_user_is_group_member(ip, group_id, user_id)` — `RecordNotFoundError` (404), ha a célszemély nem tagja a csoportnak (ezt használja a jelenlét-jelölés célszemélyére és a felkérés meghívottjára).
- `_serialize_event_rsvp` / `_serialize_event_attendance` / `_serialize_event_invitation` — a meglévő `_serialize_group_calendar_event` mintájára.

Új publikus metódusok: `seteventrsvp`, `geteventrsvp`, `markeventattendance`, `geteventattendance`, `createeventinvitation`, `respondeventinvitation`, `geteventinvitation`. Mindegyik: dekódolja a `group_id`-t (`GroupID().decode`), az esemény-azonosítót (`_to_uuid`), ellenőrzi hogy az esemény a csoporthoz tartozik-e és `SINGLE`-e, majd a megfelelő service osztályt/lekérdezést hívja. A hívó user_id-ját a Bearer tokenből `AccessTokenUserID(ip=ip, access_token=group.Bearer)` oldja fel (facade-szinten, nem a route-ban — ez eltér a `post`-domain route-jaitól, de a `group.py`-ban már importálva volt ez a segédfüggvény pontosan erre a célra).

`respondeventinvitation`: elfogadáskor (`status == "ACCEPTED"`) automatikusan meghívja a `SetEventRsvp`-t `GOING` (elutasításkor `NOT_GOING`) státusszal — ez a facade felelőssége, nem a `RespondEventInvitation` service-é.

## 7. API végpontok

`app/api/v1/group_route.py`, `_register_calendar_routes()` → kiszervezve egy új `_register_calendar_rsvp_routes()` metódusba (a flake8 `--max-complexity=10` limit miatt, a `_register_post_routes`/`_register_post_crud_routes` mintát követve).

| route | permission | rate limit |
|---|---|---|
| `POST /v1/group/calendar/event/rsvp/set` | `group.calendar.event.rsvp` | 60/5 perc |
| `POST /v1/group/calendar/event/rsvp/get` | `group.calendar.event.rsvp` | 120/2 perc |
| `POST /v1/group/calendar/event/attendance/mark` | `group.calendar.event.attendance.mark` | 40/5 perc |
| `POST /v1/group/calendar/event/attendance/get` | `group.calendar.event.attendance.read` | 90/2 perc |
| `POST /v1/group/calendar/event/invite/create` | `group.calendar.event.invite` | 30/5 perc |
| `POST /v1/group/calendar/event/invite/respond` | `group.calendar.event.rsvp` (**szándékosan** nem `.invite` — a válaszadás a meghívott joga) | 30/5 perc |
| `POST /v1/group/calendar/event/invite/get` | `group.calendar.event.invite` | 90/2 perc |

Minden végpont `409`-et ad, ha az esemény nem `SINGLE`, és `404`-et, ha az esemény/tag nem található a csoportban.

## 8. Sémák

`app/schemas/IN/group.py` végére került (a fájl csak 180 sor volt, nem indokolt külön fájl): `SetEventRsvp`, `GetEventRsvp`, `MarkEventAttendance`, `GetEventAttendance`, `CreateEventInvitation`, `RespondEventInvitation`, `GetEventInvitation` — mind `GroupBaseModel`-ből öröklődik (`group_id` + `Bearer`). Exportálva `schemas/IN/__init__.py`-ból.

## 9. Dokumentáció

- `docs/api_endpoints_teljes_hu.md` — 7 új endpoint-szekció a meglévő `/v1/group/calendar/event/*` blokk végére szúrva, a fájl saját sablonját követve (Jogosultságok / Működés / Használat / Paraméterek / Válasz szerkezet / Tipikus hibák).
- `docs/permissions_frontend_hu.md` — 4 új sor a jogosultság-mátrixban.

## 10. Tesztek

`tests/unit/test_event_rsvp_service.py` — 10 teszt, a `test_sprint_service.py` konvencióját követi (in-memory SQLite, `monkeypatch.setattr(modul, "SessionLocal", session_factory)`, `pytest.raises(HTTPException)` + `exc.value.status_code` ellenőrzés — **fontos:** a projekt domain-kivételei (`RecordNotFoundError`, `BusinessRuleError` stb.) a saját `__init__`-jükben azonnal `HTTPException`-t dobnak, tehát tesztben mindig `HTTPException`-re kell `pytest.raises`-elni, nem a domain-kivétel típusára).

Lefedett esetek: RSVP insert+update (upsert), userenkénti függetlenség, SERIES-esemény elutasítása, jelenlét-jelölés audit-történet (2 jelölés → 2 audit sor, helyes previous/new értékekkel), duplikált felkérés elutasítása, elfogadás → automatikus GOING RSVP, elutasítás → `NOT_GOING` RSVP, DECLINED meghívás újrameghívása → PENDING, kétszeri válaszadás elutasítása, válaszadás létező felkérés nélkül, jelenlét-jelölés nem-taghoz.

Eredmény: **10/10 zöld** (izoláltan és a `test_permissions_scope_enforcement.py`-vel együtt futtatva is).

## 11. Statikus ellenőrzések

- **flake8** (`--max-complexity=10`): tiszta, 0 találat az összes érintett fájlon. (Két komplexitási hibát menet közben javítottunk: a migráció `downgrade()`-jét és a `_register_calendar_routes`-ot.)
- **bandit** (`-ll -ii`): tiszta, 0 találat.
- **mypy** (`app/ --strict --pretty`, a valós CI-parancs a `.github/workflows/typecheck.yml`-ből — a CLAUDE.md-ben szereplő `mypy .` ezzel szemben elavult): az új fájlokon ugyanazok a hibaminták jelennek meg (`Cannot find implementation... db.base`, `Class cannot subclass "Base"`, hiányzó return type-ok), mint a **teljes meglévő kódbázisban mindenhol** (pl. `group_calendar_event_model.py`-n is) — ez egy környezeti (sandbox-specifikus import-feloldási) probléma, nem valódi regresszió. Ellenőrizve: nincs olyan hibakategória, ami *csak* az új fájlokban jelenne meg.
- **pyright**: nem futtatható ebben a sandboxban (nincs node/npx telepítve).

## 12. Ismert korlátok / follow-up

- **Értesítések** (RSVP-emlékeztető, felkérés-értesítés, "utólag jelenlévőnek jelöltek" push/mail/telegram) — nincs bekötve, külön feladat.
- **SERIES/EXCEPTION támogatás** — előfeltétele egy szerveroldali RRULE-kiszámító szolgáltatás megépítése (stabil occurrence-kulccsal), utána bővíthető az `occurrence_at` mezővel.
- **Nincs "csak a saját felkéréseim" endpoint** — a `invite/get` esemény-szinten listáz, nem user-szinten (ez így volt speckezve, a plan §6-ban sem szerepelt ilyen külön endpoint).
- **`Leader`-only alapértelmezett hozzáférés** — ha kell, hogy sima tagok is kapjanak RSVP-jogot alapból, az egy külön döntés (pl. egy alapértelmezett "Member" szerepkör bevezetése), ami ezen a körön kívül esik.

## 13. Környezeti megjegyzés (a sandboxra vonatkozik, nem a kódra)

Ez a sandbox Python 3.14-et futtat egy `.venv`-ből. Bármelyik teszt, ami `*_route.py` fájlt importál (FastAPI route-regisztráció) vagy `asyncio.run()`-t hív, **szegfaultol interpreter-leállításkor** (`pyrate_limiter` háttérszál + asyncio/fastapi race — ugyanez reprodukálható a teljesen tőlem független `test_sprint_service.py`, `test_task_route_user_id_decode.py`, `test_mcp_auth.py` fájlokon is). A tesztek eredménye a crash *előtt* helyesen kiíródik, csak utána omlik össze a process — ha valaki ebben a sandboxban dolgozik tovább, ne lepődjön meg rajta, ez nem az itt leírt funkcióhoz kötődik.

A `.venv/bin/python3` bináris egyébként hiányzó futtatási jogosultsággal volt jelen a session elején (`chmod +x` szükséges volt hozzá).

## 14. Érintett fájlok (csak ez a funkció, a branch másik, párhuzamos Sprint feature-je nélkül)

**Módosítva:**
- `app/api/v1/group_route.py`
- `app/conf/default/group_link.py`
- `app/conf/default/group_permission.py`
- `app/models/__init__.py`
- `app/schemas/IN/__init__.py`
- `app/schemas/IN/group.py`
- `app/services/group/group.py`
- `app/services/group/utils/create/__init__.py`
- `app/services/group/utils/modify/__init__.py`
- `docs/api_endpoints_teljes_hu.md`
- `docs/permissions_frontend_hu.md`

**Új fájlok:**
- `app/alembic/versions/04cd0c8f1a92_add_event_rsvp_attendance_invitation.py`
- `app/models/calendar/event_attendance_audit_model.py`
- `app/models/calendar/event_attendance_model.py`
- `app/models/calendar/event_invitation_model.py`
- `app/models/calendar/event_rsvp_model.py`
- `app/services/group/utils/create/event_attendance.py`
- `app/services/group/utils/create/event_invitation.py`
- `app/services/group/utils/create/event_rsvp.py`
- `app/services/group/utils/modify/event_invitation.py`
- `tests/unit/test_event_rsvp_service.py`
- `docs/event_rsvp_attendance_invitation_valtozasok_hu.md` (ez a fájl)

**Nem érinti ez a funkció** (a branchen lévő, párhuzamos, be nem fejezett Sprint feature része): `.example_env`, `.gitignore`, `app/core/config.py`, `app/main.py`, `app/models/task/task_sprint.py`, `app/alembic/versions/27edacde0bec_task_sprint.py`, `app/api/v1/sprint_route.py`, `app/schemas/IN/sprint.py`, `app/schemas/JSON/sprint/`, `app/services/task/sprint/`, `tests/unit/test_sprint_service.py`.
