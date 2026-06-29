# Worf API

A FastAPI-based backend application providing authentication, group management, task tracking, file storage, calendar, notifications, and more.

## Tech Stack

| Component | Technology |
|---|---|
| **Framework** | FastAPI 0.128 |
| **Python** | 3.12 (dev) / 3.14 (Docker) |
| **Database** | PostgreSQL 17 (also supports MariaDB/MySQL) |
| **Cache/Rate Limit** | Redis |
| **File Storage** | MinIO, AWS S3, or Cloudflare R2 |
| **Auth** | JWT (HS256/HS384/HS512), Argon2 password hashing, TOTP MFA |
| **Notifications** | Telegram bot, Expo push notifications, Email (SMTP) |
| **Monitoring** | Sentry |
| **Migrations** | Alembic |
| **CI** | GitHub Actions (lint → typecheck → security → test → coverage) |

## Quick Start

```bash
cp .example_env .env          # fill in secrets
docker compose up -d          # starts db, redis, app, minio
```

Or run directly (requires Postgres + Redis running):

```bash
cd app && pip install -r requirements.txt && python main.py
```

## Architecture

### Entrypoint
`app/main.py` initializes the FastAPI app, runs Alembic migrations, seeds default config, and registers routers.

### API Routers
| Router | Description |
|---|---|
| `auth` | Authentication (register, login, logout, email verify, password reset) |
| `auth_frontend` | OAuth frontend routes |
| `group` | Group management, roles, permissions |
| `task` | Task CRUD, comments, history |
| `user` | User management |
| `role` | Role & permission management |
| `global` | Global/utility endpoints |
| `files` | File upload/download (S3/MinIO/R2, conditional) |
| `telegram` | Telegram bot integration (conditional) |

### Models
SQLAlchemy ORM models organized by domain:
- **Auth** — users, devices, OAuth, 2FA, email verification, Telegram linking
- **Group** — groups, members, roles, permissions, group tasks
- **Task** — tasks, comments, history, categories
- **User** — users, activity logs
- **Files** — files, shares, audit logs/metadata
- **Calendar** — personal & group calendars and events
- **Post** — posts and categories
- **Notification** — push tokens, mail logs, notification logs/preferences
- **Permissions** — permissions, roles, role-permission mapping
- **Security** — banned IPs, locked users, account security logs

### Key Features
- **JWT authentication** with configurable algorithm and secret
- **TOTP-based MFA** (Time-based One-Time Password)
- **Email verification** and password reset flows
- **Role-based access control** (RBAC) with granular permissions
- **File storage** with audit logging, sharing, garbage collection
- **Rate limiting** via `fastapi-limiter` + Redis
- **Security headers** (HSTS, X-Content-Type-Options, X-Frame-Options, etc.)
- **Sentry integration** for error tracking
- **Expo push notifications** for mobile apps

## Configuration

All configuration is via environment variables (see `.example_env`):

- `ENV=prod` — disables `/docs`, `/redoc`, `/openapi.json` and restricts CORS to HTTPS origins
- `DB_TYPE` — `postgresql`, `mariadb`, or `mysql`
- `STORAGE_PROVIDER` — `minio`, `s3`, or `r2`
- `TELEGRAM` — enable Telegram bot integration
- `MAIL` — enable email sending via SMTP
- `SENTRY_ENABLED` — enable Sentry error tracking

## Development

```bash
cd app
pip install -r requirements.txt
# Ensure Postgres and Redis are running
python main.py
```

### Tests

```bash
cd app
pytest tests/unit/ -v                # unit tests
pytest tests/integration/ -v         # integration tests
pytest --cov=app --cov-report=term-missing  # coverage (80% threshold)
```

### Type Checking

```bash
pyright              # strict mode
mypy .               # excludes alembic/
```

### Linting & Security

```bash
flake8 . --format=gl-codeclimate     # lint
bandit -r . -ll -ii                  # security scan
pip-audit --format json              # dependency audit
```

## Docker

```bash
docker compose down && docker compose build && docker compose up -d  # full rebuild
```

Services: `worf_db` (PostgreSQL 17), `worf_redis` (Redis), `worf_server` (FastAPI app), `worf-minio` (file storage).

## Docs

API documentation is available at `/docs` (Swagger) and `/redoc` (ReDoc) in non-prod environments. Detailed Hungarian-language docs are in `docs/`.

## License

Internal project.
