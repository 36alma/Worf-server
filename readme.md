# Worf API

A FastAPI-based backend application providing authentication, group management, task and sprint tracking, posts, meeting minutes, file storage, calendar (RSVP/invitations), notifications, an OAuth 2.1 authorization server and an MCP endpoint.

## Tech Stack

| Component | Technology |
|---|---|
| **Framework** | FastAPI 0.136 |
| **Python** | 3.12 (CI/dev) / 3.13 (Docker) |
| **Database** | PostgreSQL 17 (also supports MariaDB/MySQL) |
| **Cache/Rate Limit** | Redis |
| **File Storage** | MinIO, AWS S3, or Cloudflare R2 |
| **Auth** | JWT (HS256/HS384/HS512), Argon2 password hashing, TOTP/email MFA, OAuth 2.1 (authorization + resource server) |
| **AI integration** | MCP server at `/mcp` |
| **Notifications** | Telegram bot, Expo push notifications, Email (SMTP) |
| **Monitoring** | Sentry |
| **Migrations** | Alembic |
| **CI** | GitHub Actions (lint, typecheck, security, test + coverage — independent jobs) |

## Quick Start

```bash
cp .example_env .env          # fill in secrets
docker compose up -d          # starts db, redis, app, minio, loki, grafana
```

The app refuses to start until these are changed in `.env`: `DB_PASS`, `AUTH_JWT_SECRET`, `DATA_ENCRYPTION_KEY`, `DATA_ENCRYPTION_SALT`, and the empty encryption keys from `GROUP_KEY` to `NOTIFICATION_DATA_KEY`. Generate the salt and each empty key separately with `python3 -c "import secrets; print(secrets.token_hex(32))"`.

`docker compose` also requires `MINIO_ROOT_PASSWORD` (at least 8 characters) and `GRAFANA_ADMIN_PASSWORD`. While either is empty, every `docker compose` command stops with an error; with a placeholder value (such as `PASSWORD` or `admin`) the affected container refuses to start.

Machine-specific compose settings go into `docker-compose.override.yml` (git-ignored, loaded automatically).

Or run directly (requires Postgres + Redis running):

```bash
cd app && pip install -r requirements.txt
DB_HOST=localhost REDIS_HOST=localhost python main.py
```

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

## Architecture

### Entrypoint
`app/main.py` initializes the FastAPI app, runs Alembic migrations, seeds default config, and registers routers.

### API Routers
| Router | Description |
|---|---|
| `auth` | Authentication (register, login, logout, refresh, email verify, password reset, MFA) |
| `auth_frontend` | OAuth frontend routes |
| `group` | Group management, roles, permissions, group posts/calendar |
| `task` | Task CRUD, comments, history, categories |
| `sprint` | Sprint lifecycle and backlog |
| `palette` | Slash-command palette |
| `dashboard` | Dashboard data |
| `search` | Cross-group search (tasks, posts, minutes, file names, groups) and similar-item lookup |
| `notification` | Notification inbox, preferences, opt-out |
| `user` | User management |
| `role` | Role & permission management |
| `global` | Global/utility endpoints |
| `push` | Expo push token management |
| `mcp` | MCP server mounted at `/mcp` |
| `files`, `folders`, `minutes` | File/folder storage and meeting minutes (only if `STORAGE_PROVIDER` is set) |
| `telegram` | Telegram bot integration (only if `TELEGRAM=true`) |
| `oauth` (token, authorize, metadata, admin; register if `OAUTH_DCR_ENABLED`) | OAuth 2.1 server (only if `OAUTH_ENABLED=true`) |

### Models
SQLAlchemy ORM models organized by domain:
- **Auth** — devices, OAuth clients/tokens, 2FA, email verification, password reset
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

### Background jobs
`services/scheduler.py` runs `CleanupScheduler` (expired data cleanup) and `PostPublishScheduler` (publishes scheduled posts) from the app lifespan.

### Key Features
- **JWT authentication** with configurable algorithm and secret
- **TOTP / email MFA** and refresh-token families with session revocation (logout, password change/reset)
- **OAuth 2.1 + MCP** — Worf acts as authorization and resource server
- **Email verification** and password reset flows
- **Role-based access control** (RBAC) with granular permissions
- **File storage** with folders, audit logging, user/group/link sharing, garbage collection
- **Posts** with tags, comments, review workflow, revisions, scheduling, trash
- **Meeting minutes** with archive/trash and audit log (`minutes.log`)
- **Field-level AES-GCM encryption** of sensitive data and opaque (non-deterministic) public IDs
- **Rate limiting** via `fastapi-limiter` + Redis, shared by all workers/replicas (falls back to per-process counting while Redis is down)
- **Security headers** (HSTS, X-Content-Type-Options, X-Frame-Options, etc.)
- **Sentry integration** for error tracking
- **Expo push notifications** for mobile apps

## Configuration

All configuration is via environment variables (see `.example_env`), read and validated once in `app/core/config.py` — the app refuses to start with placeholder secrets:

- `ENV=prod` — disables `/docs`, `/redoc`, `/openapi.json` and restricts CORS to HTTPS origins
- `DB_TYPE` — `postgresql`, `mariadb`, or `mysql`
- `STORAGE_PROVIDER` — `minio`, `s3`, or `r2`
- `TELEGRAM` — enable Telegram bot integration (requires webhook secret)
- `OAUTH_ENABLED` / `OAUTH_DCR_ENABLED` — enable the OAuth 2.1 server / dynamic client registration
- `MAIL_ENABLED` — enable email sending via SMTP
- `SENTRY_ENABLED` — enable Sentry error tracking

## Development

```bash
cd app
pip install -r requirements-dev.txt   # requirements.txt + dev-only packages
# Ensure Postgres and Redis are running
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

Services: `worf_db` (PostgreSQL 17), `worf_redis` (Redis), `worf_server` (FastAPI app), `worf-minio` (file storage), `worf_loki` (logs), `worf_grafana` (log viewer).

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
