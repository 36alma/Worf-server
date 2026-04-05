# API Dokumentáció

## Endpoint

- **Név:** Task módosítása
- **Metódus:** `POST`
- **Útvonal:** `/v1/task/modify`
- **Leírás:** Egy meglévő task mezőinek részleges módosítása egy adott csoporton belül.

## Jogosultságok (Permissions)

Az endpoint sikeres hívásához az alábbi feltételeknek egyszerre kell teljesülniük:

1. **Érvényes Bearer token**
   - A token a kérés törzsében a `Bearer` mezőben érkezik.
   - A tokenből a backend kinyeri a felhasználó azonosítóját.

2. **Csoporttagság**
   - A felhasználónak tagjának kell lennie a megadott `group_id` csoportnak.

3. **Csoportszerepkör feloldhatóság**
   - A tokennek tartalmaznia kell a csoportszerepkört (`group_role_id`), vagy
   - a token `group_roles` mezőjében feloldhatónak kell lennie az aktuális csoporthoz tartozó szerepkörnek.

4. **Szükséges jogosultság**
   - Kötelező csoportjogosultság: `group.task.modify`

5. **Kötelező hálózati fejléc**
   - A route implementációja elvárja az `x-forwarded-for` fejlécet is.
   - Hiánya esetén a kérés elutasításra kerül.

## Működés

Az endpoint működése lépésenként:

1. Jogosultság-ellenőrzés történik (`RequiredGroupPermissions("group.task.modify")`).
2. A rendszer beolvassa az `x-forwarded-for` fejlécet.
3. A `group_id` értéket megpróbálja:
   - titkosított csoportazonosítóként visszafejteni, vagy
   - sima UUID-ként értelmezni.
4. A `task_id` mezőt UUID-re validálja.
5. Ellenőrzi, hogy a task ténylegesen a megadott csoporthoz tartozik.
6. Csak a kérésben ténylegesen megadott és valid értékű mezőket módosítja.
7. Visszaadja a módosított mezők listáját.

Fontos működési részletek:

- Ez **részleges módosítás**: a nem küldött mezők változatlanok maradnak.
- `null` érték küldése több opcionális mezőnél nem törli a mezőt, hanem jellemzően változatlanul hagyja.
- A `task_group_id` mező használatával a task másik csoporthoz rendelhető (ha UUID-ként érvényes).
- Ha egyetlen mező sem változik, a `changes` mező `null` lehet.

## Használat

### Kérés formátuma

- **URL:** `/v1/task/modify`
- **Metódus:** `POST`
- **Header:**
  - `x-forwarded-for: <client-ip>` (kötelező)
  - `Content-Type: application/json` (HTTP fejlécként javasolt)
- **Body:** JSON

### Példa kérés (`curl`)

```bash
curl -X POST "https://api.pelda.hu/v1/task/modify" \
  -H "Content-Type: application/json" \
  -H "x-forwarded-for: 203.0.113.25" \
  -d '{
    "Bearer": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9....",
    "content-type": "application/json",
    "group_id": "f4d8e4f2-8f2e-4e7f-a6e9-27f8ad6f8c12",
    "task_id": "f4028be8-1c18-7a1b-83fb-5f4184b03e81",
    "summary": "Feladat összefoglaló frissítve",
    "status": "IN_PROGRESS",
    "priority": "HIGH",
    "story_points": 8,
    "due_at": "2026-04-15T15:30:00+00:00",
    "is_archived": false
  }'
```

### Sikeres válasz (példa)

```json
{
  "task_id": "f4028be8-1c18-7a1b-83fb-5f4184b03e81",
  "changes": [
    "summary",
    "status",
    "priority",
    "story_points",
    "due_at",
    "is_archived"
  ]
}
```

### Sikeres válasz változás nélkül (példa)

```json
{
  "task_id": "f4028be8-1c18-7a1b-83fb-5f4184b03e81",
  "changes": null
}
```

## Paraméterek

### Header paraméterek

| Név | Típus | Kötelező | Leírás |
|---|---|---|---|
| `x-forwarded-for` | `string` | Igen | A kliens IP címe. Hiányában a route `401 Authentication failed` hibát ad. |

### Body paraméterek

| Név | Típus | Kötelező | Leírás |
|---|---|---|---|
| `Bearer` | `string` | Igen | Access token. Ebből történik a felhasználó azonosítás és jogosultság-ellenőrzés. |
| `content-type` | `string` | Nem | Technikai mező a bemeneti sémában. Alapérték: `application/json`. |
| `group_id` | `string` | Igen | Csoport azonosító. Elfogad titkosított group ID-t és sima UUID-t is. |
| `task_id` | `string` | Igen | A módosítandó task UUID azonosítója. |
| `summary` | `string` | Nem | Feladat rövid címe/összefoglalója. |
| `description` | `string` | Nem | Részletes leírás. |
| `task_type` | `string` | Nem | Task típus. Megengedett értékek: `STORY`, `TASK`, `BUG`, `EPIC`, `SUBTASK`. |
| `status` | `string` | Nem | Állapot. Megengedett értékek: `TODO`, `IN_PROGRESS`, `IN_REVIEW`, `DONE`, `BLOCKED`. |
| `priority` | `string` | Nem | Prioritás. Megengedett értékek: `LOWEST`, `LOW`, `MEDIUM`, `HIGH`, `HIGHEST`. |
| `assignee_id` | `string` (UUID) | Nem | Felelős felhasználó azonosítója. |
| `reporter_id` | `string` (UUID) | Nem | Bejelentő felhasználó azonosítója. |
| `task_group_id` | `string` (UUID) | Nem | Ha megadod, a task `group_id` mezője erre frissülhet. |
| `story_points` | `integer` | Nem | Story point becslés. |
| `due_at` | `string` (ISO-8601 datetime) | Nem | Határidő dátum/idő. |
| `started_at` | `string` (ISO-8601 datetime) | Nem | Elindítás dátum/idő. |
| `completed_at` | `string` (ISO-8601 datetime) | Nem | Befejezés dátum/idő. |
| `is_archived` | `boolean` | Nem | Archivált állapot jelölése. |

## Válasz szerkezet

| Név | Típus | Leírás |
|---|---|---|
| `task_id` | `string` | A módosított task azonosítója. |
| `changes` | `array[string] \| null` | A ténylegesen módosított mezők nevei; `null`, ha nem történt tényleges változás. |

## Tipikus hibák

| HTTP kód | `detail` | Mikor fordul elő |
|---|---|---|
| `401` | `Authentication failed.` | Hiányzó/hibás token vagy hiányzó `x-forwarded-for`. |
| `403` | `Permission denied.` | A felhasználó nem csoporttag, vagy nincs `group.task.modify` joga. |
| `404` | `Record not found.` | A task nem található a megadott csoportban. |
| `409` | `Unable to save the record. Please try again later.` | Integritási hiba módosítás közben (pl. idegen kulcs probléma). |
| `422` | `Validation failed.` | Hibás UUID vagy érvénytelen kötelező mező. |
| `429` | `Too Many Requests` | Rate limit túllépése. |

