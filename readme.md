# Worf API

A FastAPI-based backend application providing authentication, group management, task and sprint tracking, posts, polls, meeting minutes, file storage, calendar (RSVP/invitations), notifications, an OAuth 2.1 authorization server, an MCP endpoint and an optional GDPR-aware audit log.

## Tech Stack

| Component | Technology |
|---|---|
| **Framework** | FastAPI 0.136 |
| **Python** | 3.12 (CI/dev) / 3.13 (Docker) |
| **Database** | PostgreSQL 17 |
| **Cache/Rate Limit** | Redis |
| **File Storage** | MinIO, AWS S3, or Cloudflare R2 |
| **Auth** | JWT (HS256/HS384/HS512), Argon2 password hashing, TOTP/email MFA, OAuth 2.1 (authorization + resource server) |
| **AI integration** | MCP server at `/mcp` |
| **Notifications** | Telegram bot, Expo push notifications, Email (SMTP) |
| **Logs** | Loki, viewed in Grafana |
| **Monitoring** | Sentry |
| **Migrations** | Alembic |
| **CI** | GitHub Actions (lint, typecheck, security, test + coverage — independent jobs) |

## Quick Start

```bash
cp .example_env .env          # fill in secrets
docker compose up -d          # runs the migrations, then starts db, redis, app, minio, loki, grafana
```

The app refuses to start until these are changed in `.env`: `DB_PASS`, `AUTH_JWT_SECRET`, `DATA_ENCRYPTION_KEY`, `DATA_ENCRYPTION_SALT`, and the empty encryption keys from `GROUP_KEY` to `NOTIFICATION_DATA_KEY`. Generate the salt and each empty key separately with `python3 -c "import secrets; print(secrets.token_hex(32))"`.

`docker compose` also requires `MINIO_ROOT_PASSWORD` (at least 8 characters) and `GRAFANA_ADMIN_PASSWORD`. While either is empty, every `docker compose` command stops with an error; with a placeholder value (such as `PASSWORD` or `admin`) the affected container refuses to start.

Machine-specific compose settings go into `docker-compose.override.yml` (git-ignored, loaded automatically).

Or run directly (requires Postgres + Redis running):

```bash
cd app && pip install -r requirements.txt
DB_HOST=localhost dotenv -f ../.env run --no-override -- alembic upgrade head
DB_HOST=localhost REDIS_HOST=localhost python main.py
```

The app does not migrate the database: it refuses to start until the schema is at the latest revision. Alembic does not read `.env` by itself, hence the `dotenv` wrapper.

`python main.py` loads the `.env` from the repo root. Variables already set in the shell take precedence, which is how the command above replaces the compose host names. `MINIO_ENDPOINT` and `LOKI_URL` also use compose host names: point them to `http://localhost:9000` and `http://localhost:3100` the same way if you need file storage or logs.

If the server does not start, the reason is printed to the console (`docker compose logs worf_app`). Once it is running, application logs go to Loki only.

### First admin user

The first admin account cannot be created through the API. Start the server once with `LOAD_DEFAULT_CONFIG = True` (the default in `.example_env`), then run:

```bash
docker compose exec worf_app python scripts/create_root_user.py --email admin@example.com --full-name "Anna Kovács"
```

Without Docker, from the `app` directory:

```bash
DB_HOST=localhost REDIS_HOST=localhost python scripts/create_root_user.py --email admin@example.com --full-name "Anna Kovács"
```

The script asks for the password. The full name must be at least two capitalized words.

## Database migrations

The app never migrates the database itself: it refuses to start while the schema is behind. With Docker Compose the one-off `migrate` service runs `alembic upgrade head` before the app. On a new installation `docker compose up -d` is all you need. When you update an existing one, go through the steps below so that you have a backup before anything changes.

### Updating, step by step

Run these from the repository root.

1. Get the new version:

   ```bash
   git pull
   docker compose build          # or: docker compose pull, for the published image
   ```

2. Compare your `.env` with `.example_env` and add the new settings.

3. Stop everything that writes to the database:

   ```bash
   docker compose --profile audit --profile audit-api stop worf_app audit-sealer audit-verifier audit-maint audit-api
   ```

4. Back up the database and the roles (the dump does not contain the roles). Both files hold sensitive data, so keep them outside the repository:

   ```bash
   install -d -m 700 ~/worf-backup
   docker compose exec -T worf_db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > ~/worf-backup/worf.dump
   docker compose exec -T worf_db sh -c 'pg_dumpall -U "$POSTGRES_USER" --globals-only' > ~/worf-backup/worf_roles.sql
   ```

5. See what is going to run. The first command prints the revision you are on, the second the migrations from there to the newest one (the last line is your current revision):

   ```bash
   docker compose run --rm migrate alembic current
   docker compose run --rm migrate alembic history -r current:head
   ```

6. Migrate:

   ```bash
   docker compose run --rm migrate
   ```

7. Check that the revision is now marked `(head)`:

   ```bash
   docker compose run --rm migrate alembic current
   ```

8. Start again and check the app:

   ```bash
   docker compose up -d
   docker compose --profile audit up -d      # only if the audit log is enabled
   docker compose logs worf_app
   ```

> **Updating from revision `b3d5f7a9c1e4` or earlier deletes data for good:** the stored plain client IP addresses (security log, devices, file activity) and the existing IP bans.

### If something goes wrong

Restore the backup from step 4, with the app still stopped, then go back to the previous version. Do not rely on `alembic downgrade`: it does not bring deleted data back.

```bash
docker compose exec -T worf_db sh -c 'pg_restore -U "$POSTGRES_USER" --clean --create --if-exists -d postgres' < ~/worf-backup/worf.dump
```

On a new database server load `worf_roles.sql` with `psql` first. If the audit log is enabled, also follow [After restoring a database backup](#after-restoring-a-database-backup).

### Without Docker

```bash
cd app
pip install -r requirements.txt
DB_HOST=localhost dotenv -f ../.env run --no-override -- alembic current
DB_HOST=localhost dotenv -f ../.env run --no-override -- alembic history -r current:head
DB_HOST=localhost dotenv -f ../.env run --no-override -- alembic upgrade head
```

Back up with `pg_dump` first. If the database roles are separated, put `DB_USER=worf_migrator DB_PASS=...` in front of the commands.

## Architecture

### Entrypoint
`app/main.py` initializes the FastAPI app, checks that the database is at the latest Alembic revision (migrations run in the separate `migrate` compose service), seeds default config, and registers routers.

### API Routers
| Router | Description |
|---|---|
| `auth` | Authentication (register, login, logout, refresh, email verify, password reset, MFA) |
| `oauth` account pages | Password reset, email verification and email change revert pages under `/oauth` |
| `security` | Own sessions and devices, 2FA backup codes, data export request, account locks and IP bans |
| `audit` | Own and group audit log (only if `AUDIT_ENABLED=true`) |
| `group` | Group management, roles, permissions, group posts/calendar |
| `task` | Task CRUD, comments, history, categories |
| `sprint` | Sprint lifecycle and backlog |
| `poll`, `vote` | Polls and voting |
| `palette` | Slash-command palette |
| `dashboard` | Dashboard data |
| `search` | Cross-group search (tasks, posts, minutes, file names, groups) and similar-item lookup |
| `notification` | Notification inbox, preferences, opt-out |
| `user` | User management |
| `role` | Role & permission management |
| `global` | Global/utility endpoints |
| `push` | Expo push token management |
| `mcp` | MCP server mounted at `/mcp` |
| `health` | Liveness check (`/v1/health/live`) |
| `files`, `folders`, `minutes` | File/folder storage and meeting minutes (only if `STORAGE_PROVIDER` is set) |
| `telegram` | Telegram bot integration (only if `TELEGRAM=true`) |
| `oauth` (token, authorize, metadata, admin; register if `OAUTH_DCR_ENABLED`) | OAuth 2.1 server (only if `OAUTH_ENABLED=true`) |

### Models
SQLAlchemy ORM models organized by domain:
- **Auth** — devices, OAuth clients/tokens, 2FA and backup codes, email verification, email change revert, password reset
- **Group** — groups, members, roles, permissions, group tasks
- **Task** — tasks, comments, history, categories, sprints
- **User** — users, activity logs
- **Files** — files, folders, shares (user/group/link), stars, audit logs/metadata
- **Minutes** — meeting minutes, agenda, participants, attachments, tags, history
- **Calendar** — personal & group calendars and events, RSVP, attendance, invitations
- **Post** — posts, categories, tags, comments, links, reads, reviews, revisions, status (trash/scheduled/pinned)
- **Notification** — inbox, push tokens, mail logs, notification logs, opt-out
- **Permissions** — permissions, roles, role-permission mapping
- **Security** — banned IPs, locked users, account security logs
- **Telegram** — link tokens
- **Poll / Vote** — polls, options, votes and voting tokens

### Background jobs
`services/scheduler.py` runs `CleanupScheduler` (expired data cleanup and retention), `PostPublishScheduler` (publishes scheduled posts) and `ThumbnailRetryScheduler` from the app lifespan. The audit log has its own containers, see [Audit log](#audit-log).

### Key Features
- **JWT authentication** with configurable algorithm and secret
- **TOTP / email MFA** with backup codes, and refresh-token families with session revocation (logout, password change/reset)
- **Account protection** — temporary account lockout and IP bans (enabled by `BAN_HMAC_KEY`), a list of signed-in devices and connected apps
- **Security notices** — users are told about password, email and 2FA changes and new applications; the previous email address gets a 7-day link that reverts an email change (needs `MAIL_ENABLED`)
- **Audit log** — optional, append-only and sealed, with encrypted IP addresses, see [Audit log](#audit-log)
- **OAuth 2.1 + MCP** — Worf acts as authorization and resource server
- **Email verification** and password reset flows
- **Role-based access control** (RBAC) with granular permissions
- **File storage** with folders, audit logging, user/group/link sharing, garbage collection
- **Posts** with tags, comments, review workflow, revisions, scheduling, trash
- **Meeting minutes** with archive/trash and their own audit trail
- **Field-level AES-GCM encryption** of sensitive data and opaque (non-deterministic) public IDs
- **Rate limiting** via `fastapi-limiter` + Redis, shared by all workers/replicas (falls back to per-process counting while Redis is down)
- **Security headers** (HSTS, X-Content-Type-Options, X-Frame-Options, etc.)
- **Sentry integration** for error tracking
- **Expo push notifications** for mobile apps

## Configuration

All configuration is via environment variables (see `.example_env`), read and validated once in `app/core/config.py` — the app refuses to start with placeholder secrets:

- `ENV=prod` — disables `/docs`, `/redoc`, `/openapi.json` and restricts CORS to HTTPS origins
- `DB_TYPE` — `postgresql`
- `STORAGE_PROVIDER` — `minio`, `s3`, or `r2`
- `TELEGRAM` — enable Telegram bot integration (requires webhook secret)
- `OAUTH_ENABLED` / `OAUTH_DCR_ENABLED` — enable the OAuth 2.1 server / dynamic client registration
- `MAIL_ENABLED` — enable email sending via SMTP
- `TRUSTED_PROXIES` — addresses of your reverse proxies; only these may set the client IP used for rate limits and bans
- `BAN_HMAC_KEY` — enable login lockout and IP bans
- `AUDIT_ENABLED` — enable the audit log (off by default)
- `FILES_AUDIT_RETENTION_DAYS` — how long file activity records are kept (default 365)
- `SENTRY_ENABLED` — enable Sentry error tracking

## Audit log

Off by default. Switch it on only after the legal conditions for processing this data are met.

| Service | Compose profile | Job |
|---|---|---|
| `audit-sealer` | `audit` | Seals new events |
| `audit-verifier` | `audit` | Checks the seals and sends alerts |
| `audit-maint` | `audit` | Applies retention and deletes old export files |
| `audit-admin` | run on demand | Command line: search, holds, restriction, objection, erasure, export |
| `audit-api` | `audit-api` | The same for a web frontend, on `127.0.0.1:8100` by default |

Each one connects with its own database role and gets only its own keys. PostgreSQL 17 or newer is required.

### Enabling it

1. Back up the database and stop the app. Separate the database roles, as the PostgreSQL superuser:

   ```bash
   docker compose exec -T worf_db sh -c 'psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v db="$POSTGRES_DB" -f -' < app/scripts/db_roles.sql
   ```

   Open `psql` and give each role a password with `\password <role>`: `worf_migrator`, `worf_app`, `worf_audit_reader`, `worf_sealer`, `worf_verifier`, `worf_maint`, `worf_audit_admin`, `worf_audit_lookup`.

   ```bash
   docker compose exec worf_db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
   ```

   Then in `.env`:
   - write out `POSTGRES_USER` and `POSTGRES_PASSWORD` with the superuser's current values (`.example_env` copies them from `DB_USER` and `DB_PASS`, which change now),
   - set `DB_USER=worf_app` and `DB_MIGRATOR_USER=worf_migrator` with their passwords.

2. Migrate: `docker compose run --rm migrate`
3. Create the audit schema, as the superuser. This is not an Alembic migration and it runs only once:

   ```bash
   docker compose exec -T worf_db sh -c 'psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f -' < app/scripts/audit_schema.sql
   ```

4. Generate the keys. The command prints `AUDIT_IP_PUBLIC_KEY`, `AUDIT_IP_PRIVATE_KEY`, `AUDIT_IP_HMAC_KEY`, `AUDIT_SEAL_KEY` and `AUDIT_SEAL_PUBLIC_KEY` as `NAME=value` lines:

   ```bash
   cd app && python -m audit_jobs.crypto
   ```

   Copy them into `.env` and fill in the other `AUDIT_*` settings listed in `.example_env`. Keep a copy of the keys somewhere safe: they are not saved anywhere else, and without `AUDIT_IP_PRIVATE_KEY` the stored IP addresses cannot be decrypted.

   For login lockout and IP bans (optional, independent of the audit log), generate one more key. It must differ from `AUDIT_IP_HMAC_KEY`:

   ```bash
   echo "BAN_HMAC_KEY=$(openssl rand -hex 32)"
   ```
5. Set `AUDIT_ENABLED=True`, then `docker compose up -d` and `docker compose --profile audit up -d`.
6. Move the old security log into the audit log, once, preferably in the same month:

   ```bash
   docker compose exec -T worf_db sh -c 'psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f -' < app/scripts/audit_import_old_logs.sql
   ```

> The app must not connect as the PostgreSQL superuser: `db_roles.sql` turns on logging of every change a superuser makes, so user data would end up in the server log.

### Administration

```bash
docker compose run --rm audit-admin list --days 7
docker compose run --rm audit-admin --help          # all commands
docker compose run --rm audit-admin add-admin NAME  # account for audit-api
docker compose --profile audit-api up -d audit-api
```

### After restoring a database backup

A restore brings back data that was erased since the backup. `audit-maint` keeps the erasure requests in `erasures.sql` on the `audit_exports` volume, so do not roll that volume back together with the database. Before starting the app:

```bash
install -d -m 700 ~/worf-backup
docker compose run --rm -T --entrypoint cat audit-admin /export/erasures.sql > ~/worf-backup/erasures.sql
docker compose exec -T worf_db sh -c 'psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f -' < ~/worf-backup/erasures.sql
```

The script lists deleted accounts that came back; delete them again in the app.

## Development

```bash
cd app
pip install -r requirements-dev.txt   # requirements.txt + dev-only packages
# Ensure Postgres and Redis are running
DB_HOST=localhost dotenv -f ../.env run --no-override -- alembic upgrade head
DB_HOST=localhost REDIS_HOST=localhost python main.py
```

### Tests

```bash
pytest tests/unit/ -v                # unit tests
pytest tests/integration/ -v         # integration tests
pytest --cov=app --cov-report=term-missing --cov-fail-under=65  # coverage (same threshold as CI)
```

### Type Checking

```bash
pyright              # strict mode
mypy .               # excludes alembic/
```

### Linting & Security

```bash
flake8 . --max-complexity=10        # lint
bandit -r . -ll -ii                  # security scan
pip-audit -r app/requirements.txt    # dependency audit
```

## Docker

```bash
docker compose up -d --build worf_app  # rebuild and restart only the app (use this after code changes)
docker compose down && docker compose build && docker compose up -d  # full rebuild
```

A full rebuild starts with an empty Redis: `worf_redis` has no named volume, so `down` discards the OAuth client denylist, pending download/OAuth tokens and rate limit counters.

Services: `worf_db` (PostgreSQL 17), `worf_redis` (Redis), `worf_server` (FastAPI app), `worf-minio` (file storage), `worf_loki` (logs), `worf_grafana` (log viewer). `worf_migrate` runs once before the app; the audit containers start only with their profile (see [Audit log](#audit-log)).

MinIO (9000, 9001), Grafana (3001) and Loki (3100) listen on `127.0.0.1` only. From another machine use an SSH tunnel, e.g. `ssh -L 3001:127.0.0.1:3001 <server>`. Browsers upload and download files directly from MinIO, so set `MINIO_PUBLIC_ENDPOINT` to the public HTTPS address that your reverse proxy forwards to port 9000; the default `http://localhost:9000` only works in a browser on the same machine. If a reverse proxy on another host forwards to MinIO, publish the port on the internal address in `docker-compose.override.yml` (it is added to the default ports) and allow only the proxy in the firewall:

```yaml
services:
  worf-minio:
    ports:
      - "<internal-ip>:9000:9000"
```

Grafana applies `GRAFANA_ADMIN_PASSWORD` only when its volume is first created. To change it on an existing volume: `docker exec -it worf_grafana grafana cli admin reset-admin-password <new-password>`.

## Docs

API documentation is available at `/docs` (Swagger) and `/redoc` (ReDoc) in non-prod environments. Detailed Hungarian-language docs are in `docs/` (start with `docs/api_endpoints_teljes_hu.md`).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Report security issues privately, as described in [SECURITY.md](SECURITY.md).

## License

Copyright (C) 2025-2026 36alma and contributors

Worf is free software: you can redistribute it and/or modify it under the terms of the GNU Lesser General Public License, version 3 only (`LGPL-3.0-only`), as published by the Free Software Foundation. It is distributed without any warranty. See [COPYING.LESSER](COPYING.LESSER) for the license and [COPYING](COPYING) for the GNU General Public License it builds on.

The bundled Inter font (`app/static/fonts/inter`) is licensed separately under the [SIL Open Font License 1.1](app/static/fonts/inter/OFL.txt).
