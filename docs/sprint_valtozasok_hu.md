# Sprint funkció — implementációs összefoglaló és integrációs ellenőrzés

> Handoff dokumentum. Ez a funkció egy önálló `task_sprint` táblát és egy önálló `/v1/sprint/*` route-csoportot ad hozzá csoportonkénti sprintek (időszakos munkaciklusok) létrehozásához, módosításához, törléséhez és lekérdezéséhez. A branch neve: `Sprint` (ne tévesszen meg — a branchen párhuzamosan fut egy másik, ezzel a funkcióval nem összefüggő RSVP/jelenlét/felkérés feature is, ld. [[event_rsvp_attendance_invitation_valtozasok_hu]]).

## 1. Cél

Az alábbi táblázat az integrációs láncot mutatja be — minden réteget, ami ahhoz kell, hogy egy `POST /v1/sprint/create` hívás ténylegesen adatbázis-sorig fusson, jogosultság-ellenőrzéssel és dokumentált szerződéssel:

| Réteg | Fájl | Állapot |
|---|---|---|
| Adatmodell | `app/models/task/task_sprint.py` | ✅ megvan, `models/__init__.py`-ból exportálva |
| Migráció | `app/alembic/versions/27edacde0bec_task_sprint.py` | ✅ megvan, `down_revision` láncba illesztve |
| Jogosultságok (seed) | `app/conf/default/group_permission.py`, `group_link.py` | ✅ megvan, `Leader`-hez rendelve |
| Bemeneti sémák | `app/schemas/IN/sprint.py` | ✅ megvan, `schemas/IN/__init__.py`-ból exportálva |
| Kimeneti séma | `app/schemas/JSON/sprint/sprint.py` | ✅ megvan |
| Service réteg | `app/services/task/sprint/__init__.py` | ✅ megvan |
| API route | `app/api/v1/sprint_route.py` | ✅ megvan |
| Router bekötése | `app/main.py` | ✅ `include_router(sprint_router)` |
| Unit tesztek | `tests/unit/test_sprint_service.py` | ✅ 20 teszt |
| API dokumentáció | `docs/api_endpoints_teljes_hu.md` | ✅ **ebben a körben pótolva** (korábban hiányzott) |
| Jogosultság mátrix | `docs/permissions_frontend_hu.md` | ✅ **ebben a körben pótolva** (korábban hiányzott) |

A táblázat két utolsó sora volt a tényleges hiány: a kód és a tesztek már megvoltak, de a két frontend felé néző dokumentum nem tükrözte a `group.sprint.*` jogosultságokat és a hozzájuk tartozó végpontokat — ezt pótoltuk ebben a körben (ld. 8. pont).

## 2. Adatmodell

Fájl: `app/models/task/task_sprint.py`, tábla: `task_sprint`.

| mező | típus | megjegyzés |
|---|---|---|
| `id` | UUID (uuid7) | PK |
| `group_id` | UUID | FK → `groups.id`, CASCADE, indexelt |
| `sprint_name` | String(255) | kötelező |
| `sprint_goal` | Text, nullable | opcionális szabad szöveg |
| `start_date` | DateTime(tz) | kötelező, tz-aware |
| `end_date` | DateTime(tz) | kötelező, tz-aware |
| `created_at` | DateTime(tz) | `func.now()` |
| `modified_at` | DateTime(tz), nullable | csak akkor íródik, ha valóban történt módosítás |

Nincs `UniqueConstraint` — egy csoportban egyszerre több, akár időben átfedő sprint is létezhet (a rendszer ezt szándékosan nem korlátozza).

## 3. Migráció

`app/alembic/versions/27edacde0bec_task_sprint.py` — `down_revision = "d7f3a9c1e2b4"`. Idempotens `op.create_table`/`op.drop_table`, `inspector.get_table_names()` ellenőrzéssel (ez eltér az RSVP-migráció feltétel nélküli stílusától, itt védettebb formában készült).

Az RSVP funkció migrációja (`04cd0c8f1a92_...`) erre épül rá (`down_revision = "27edacde0bec"`), tehát a lánc sorrendje: `d7f3a9c1e2b4` → `27edacde0bec` (sprint) → `04cd0c8f1a92` (RSVP/attendance/invitation).

## 4. Jogosultságok

`app/conf/default/group_permission.py` (`DefaultGroupPermission.link`) — 4 új sor a `group.task.comment.delete` után:

- `group.sprint.create` — csoport sprint létrehozásának joga
- `group.sprint.read` — csoport sprintek olvasásának joga
- `group.sprint.modify` — csoport sprint módosításának joga
- `group.sprint.delete` — csoport sprint törlésének joga

`app/conf/default/group_link.py` (`DefaultGroupLinkPermission.link`) — mind a 4 hozzárendelve a `Leader` szerepkörhöz, a projekt egységes mintáját követve (nincs alapértelmezett "sima tag" szerepkör, ld. az RSVP dokumentum 1. pontját ugyanerről a döntésről).

## 5. Service réteg — `app/services/task/sprint/__init__.py`

Egyetlen `Sprint` osztály, `SessionLocal`-lal dolgozó statikus/osztálymetódusokkal:

- `CreateSprint` — ellenőrzi, hogy a csoport létezik-e (`Group().isExists`), validálja a dátumtartományt (`start_date < end_date`), majd létrehozza a sort.
- `ModifySprint` — csoport-hovatartozást ellenőriz (`_get_sprint_in_group`), csak a ténylegesen átadott mezőket írja felül, és csak akkor állítja be `modified_at`-et, ha volt tényleges változás. A dátumvalidáció a *már tárolt* és az *új* értékek keverékét ellenőrzi (pl. csak `start_date` érkezik → az új `start_date`-et a meglévő `end_date`-hez veti össze).
- `DeleteSprint` — csoport-hovatartozást ellenőriz, majd töröl.
- `GetSprint` / `ListSprints` — csoport-hovatartozáshoz kötött lekérdezések, utóbbi `start_date DESC` sorrendben, `limit`-tel.

**Időzóna-kezelés (`_as_aware`)**: a tábla oszlopai tz-aware-ek, de a kliens küldhet naiv (`tzinfo=None`) időbélyeget is — enélkül a naiv/aware összehasonlítás `TypeError`-t dobna. A `_as_aware` a `config.Timezone_OBJ`-vel címkézi fel a naiv bemenetet, mielőtt bármilyen összehasonlítás vagy tárolás történne. Ezt külön teszt is fedi (`test_modify_sprint_accepts_naive_datetime`, `test_validate_date_range_handles_mixed_awareness`).

Minden domain-hiba (`GroupNotFound`, `RecordNotFoundError`, `ValidationError`) a saját `__init__`-jében azonnal `HTTPException`-t dob — ugyanaz a mintázat, mint a többi service rétegben (`core/errorhandel.py`).

## 6. API végpontok — `app/api/v1/sprint_route.py`

Router: `prefix="/v1/sprint"`, alap rate limit `200/5 perc` a teljes routeren, ezen felül végpontonkénti szűkebb limit.

| route | permission | rate limit | body |
|---|---|---|---|
| `POST /v1/sprint/create` | `group.sprint.create` | 60/5 perc | `SprintCreate` |
| `POST /v1/sprint/modify` | `group.sprint.modify` | 60/5 perc | `SprintModify` |
| `POST /v1/sprint/delete` | `group.sprint.delete` | 50/5 perc | `SprintBase` |
| `POST /v1/sprint/get` | `group.sprint.read` | 120/2 perc | `SprintBase` |
| `POST /v1/sprint/list` | `group.sprint.read` | 120/2 perc | `SprintList` |

Mindegyik `@RequiredGroupPermissions(...)`-szel védett (`services/permissions/group_permissions.py`) — ugyanaz a dekorátor, amit a `group_route.py` és a `task_route.py` is használ. A `group_id` mind titkosított (`GroupID().decode`), mind sima UUID formában elfogadott (`_to_group_uuid` fallback), a `sprint_id` csak sima UUID (`_to_sprint_uuid`).

## 7. Sémák

- **Bemenet** (`app/schemas/IN/sprint.py`): `SprintBase` (group_id + sprint_id), `SprintCreate`, `SprintModify` (mind opcionális mező `SprintBase`-ből öröklődve), `SprintList` (group_id + limit, 1–200, alapértelmezett 50). Mind `Bearer`-ből öröklődik.
- **Kimenet** (`app/schemas/JSON/sprint/sprint.py`): `SprintSchema`, `from_attributes=True` — közvetlenül az ORM modellből épül fel (`SprintSchema.model_validate(db_sprint)`).

## 8. Dokumentáció — ez a kör pótolta a hiányt

Integráció-ellenőrzés közben kiderült, hogy bár a kód és a tesztek teljesek voltak, a két, frontend felé irányuló dokumentum nem tartalmazta a Sprint funkciót:

- **`docs/api_endpoints_teljes_hu.md`** — hiányzott mind az 5 végpont. Pótolva a fájl végére szúrva, a meglévő sablont követve (Jogosultságok / Működés / Használat / Paraméterek / Válasz szerkezet / Tipikus hibák).
- **`docs/permissions_frontend_hu.md`** — hiányzott mind a 4 `group.sprint.*` jogosultság a "Csoport jogosultságok és API-k" mátrixból. Pótolva a `group.task.comment.delete` sor után.

Ez a dokumentum (`docs/sprint_valtozasok_hu.md`) az integrációs áttekintés, az RSVP funkció hasonló handoff-dokumentumának (`docs/event_rsvp_attendance_invitation_valtozasok_hu.md`) mintájára.

## 9. Tesztek

`tests/unit/test_sprint_service.py` — 20 teszt, in-memory SQLite-ra épülő `session_factory` fixture-rel, `monkeypatch.setattr(sprint_module, "SessionLocal", session_factory)` mintával. Lefedett esetek:

- létrehozás sikeres útja (`created_at` kitöltve, `modified_at` üres)
- fordított dátumtartomány elutasítása (`422`)
- nem létező csoport elutasítása (`404`)
- csoporthoz kötött izoláció `get`/`modify`/`delete`/`list` minden műveletnél (más csoportból nem érhető el)
- részleges módosítás: csak a megadott mezők változnak, `modified_at` csak tényleges változásnál íródik
- módosításnál a *tárolt* és az *új* dátum keresztellenőrzése
- törlés utáni `404` a `get`-re
- lista sorrendje (`start_date DESC`) és `limit` érvényesülése
- route-szintű helperek (`_to_sprint_uuid`, `_to_group_uuid`) hibaágai: érvénytelen/hiányzó UUID, titkosított `group_id` dekódolás sikertelensége esetén sima UUID fallback
- naiv (tzinfo nélküli) input elfogadása tz-aware oszlopok mellett is

## 10. Ismert korlátok / follow-up

- ~~Nincs sprint–task összekapcsolás — ezért nincs backlog sem.~~ **Megoldva, lásd a 12. szakaszt.** A `Task` modell megkapta a nullable `sprint_id` mezőt, és a backlog immár pontosan `sprint_id IS NULL` — külön backlog végpont nélkül, a meglévő `/v1/task/create`, `/v1/task/modify` és `/v1/task/panel` végpontokon keresztül kezelhető.
- **Nincs "aktív sprint" fogalom.** A lista végpont dátum szerint rendez, de nincs kifejezett "jelenleg futó sprint" lekérdezés vagy állapotmező (`PLANNED`/`ACTIVE`/`CLOSED` stb.) — ha ez üzleti igény, külön mezőt és service-logikát igényel.
- **Nincs értesítés bekötve** (sprint kezdete/vége, közelgő határidő) — a `services/notifiers/` réteget ez a kör nem érinti.
- **Átfedő sprintek engedélyezettek.** Nincs ellenőrzés arra, hogy egy csoportban ne legyen két időben átfedő sprint — ha ez kell, az `_validate_date_range` mellé egy csoport-szintű átfedés-ellenőrzés szükséges.

## 11. Érintett fájlok

**Kód (korábbi kör, változatlan ebben a körben):**
- `app/alembic/versions/27edacde0bec_task_sprint.py`
- `app/api/v1/sprint_route.py`
- `app/conf/default/group_link.py`
- `app/conf/default/group_permission.py`
- `app/main.py`
- `app/models/__init__.py`
- `app/models/task/task_sprint.py`
- `app/schemas/IN/__init__.py`
- `app/schemas/IN/sprint.py`
- `app/schemas/JSON/sprint/`
- `app/services/task/sprint/`
- `tests/unit/test_sprint_service.py`

## 12. Backlog kiegészítés (task ↔ sprint kapcsolat)

**Cél:** a 10. szakaszban leírt hiány megszüntetése — legyen lehetőség taskokat sprinthez rendelni, illetve onnan explicit módon a backlogba (`sprint_id IS NULL`) visszahelyezni, új végpont bevezetése nélkül.

**Adatmodell:** `Task` (`app/models/task/task_model.py`) új mezője: `sprint_id: UUID | None`, `ForeignKey("task_sprint.id", ondelete="SET NULL")`, indexelve. Emiatt egy sprint törlésekor (`Sprint.DeleteSprint`) a hozzá tartozó taskok DB-szinten automatikusan visszakerülnek a backlogba, kód módosítása nélkül.

**Migráció:**
- `app/alembic/versions/4af208f4a2e6_add_sprint_id_to_task.py` — a `task.sprint_id` oszlop, FK és index hozzáadása, idempotens (inspector-alapú) ellenőrzéssel.
- `app/alembic/versions/05456f53ad29_add_sprint_changed_to_task_history_.py` — `SPRINT_CHANGED` érték hozzáadása a `task_history_action_type` Postgres enumhoz (`ALTER TYPE ... ADD VALUE`, külön migrációban, a `17c50c21dd4e_add_totp_to_totp_type_enum.py` mintáját követve).

**Null-kezelés:** a `/v1/task/modify` végponton egy külön `unassign_sprint: bool` mező jelzi az explicit backlogba helyezést, megkülönböztetve attól, hogy a kliens egyszerűen nem küldte a `sprint_id` mezőt. Ha mindkettő meg van adva, `unassign_sprint` nyer.

**Service réteg:**
- `app/services/task/utils/modify/task.py` — a `sprint_id`/`unassign_sprint` kezelése a deklaratív `_FIELD_SPECS` mechanizmuson kívül, külön blokkban (a tri-state igény miatt); csoport-ellenőrzés a célsprintre; `TaskHistory` sor `SPRINT_CHANGED` action type-tal.
- `app/services/task/utils/create/task.py` — opcionális `sprint_id` a task létrehozásakor, csoport-ellenőrzéssel.
- `app/services/task/task.py` — `get_task_panel` bővítve `sprint_id`/`backlog_only` szűrővel (a kettő együtt `ValidationError`).
- `app/services/task/utils/get/all.py` — a task lekérdezés válasza tartalmazza a `sprint_id`-t (ha van).

**API végpontok:** nincs új végpont és nincs új permission — `/v1/task/create`, `/v1/task/modify`, `/v1/task/panel` bővült az új mezőkkel, a meglévő `group.task.create/modify/read` jogosultságokkal.

**Tesztek:** `tests/unit/test_task_modify_service.py` (sprint hozzárendelés/leválasztás, csoport-ellenőrzés, `unassign_sprint` elsőbbsége, no-op eset), `tests/unit/test_task_panel_service.py` (`backlog_only`/`sprint_id` szűrés, egyidejű használat validációja).

**Érintett fájlok (ez a kör):**
- `app/alembic/versions/4af208f4a2e6_add_sprint_id_to_task.py`
- `app/alembic/versions/05456f53ad29_add_sprint_changed_to_task_history_.py`
- `app/models/task/task_model.py`
- `app/models/task/task_history_model.py`
- `app/schemas/IN/task.py`
- `app/api/v1/task_route.py`
- `app/services/task/task.py`
- `app/services/task/utils/create/task.py`
- `app/services/task/utils/modify/task.py`
- `app/services/task/utils/get/all.py`
- `docs/api_endpoints_teljes_hu.md`
- `tests/unit/test_task_modify_service.py`
- `tests/unit/test_task_panel_service.py`

**Dokumentáció (ez a kör):**
- `docs/api_endpoints_teljes_hu.md` (módosítva — 5 új endpoint-szekció)
- `docs/permissions_frontend_hu.md` (módosítva — 4 új sor)
- `docs/sprint_valtozasok_hu.md` (új fájl, ez a dokumentum)

**Nem érinti ez a funkció** (a branchen lévő, párhuzamos RSVP/attendance/invitation feature része, ld. [[event_rsvp_attendance_invitation_valtozasok_hu]]): `.example_env`, `.gitignore`, `app/api/v1/group_route.py`, `app/core/config.py`, `app/models/calendar/*`, `app/services/group/group.py`, `app/services/group/utils/create/event_*.py`, `app/services/group/utils/modify/event_invitation.py`, `app/schemas/IN/group.py`, `app/alembic/versions/04cd0c8f1a92_add_event_rsvp_attendance_invitation.py`, `tests/unit/test_event_rsvp_service.py`, `docs/event_rsvp_attendance_invitation_valtozasok_hu.md`.

A többi módosított fájl a git statusban (`app/api/v1/oauth/authorize_route.py`, `app/conf/notifiers/...`, `app/services/auth/...`, `app/services/oauth/authorize_service.py` stb.) egy harmadik, korábbi merge-ből (`4b220966`, `ee4aab45`, `ddc79ccc`, `7a80f4bd`) származó OAuth/auth-témájú munka, szintén független a Sprint és az RSVP funkciótól.
