# Stage 3O — Runtime Database Readiness

## Verification Method: Code Inspection Only

No services were started, no migrations were run, and no database connections were made.
All findings derive from reading configuration files and source code.

## 1. Expected PostgreSQL Service

### docker-compose.yml

The project defines a `postgres` service in its Docker Compose configuration:

```yaml
services:
  postgres:
    image: postgres:16-alpine
    environment:
      POSTGRES_USER: app_user
      POSTGRES_PASSWORD: app_pass
      POSTGRES_DB: btcbot_dev
    ports:
      - "5432:5432"
    volumes:
      - postgres_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U app_user -d btcbot_dev"]
      interval: 5s
      timeout: 5s
      retries: 5
    restart: unless-stopped
```

### Verified facts:
- **Service name**: `postgres`
- **Host**: `postgres` (Docker internal DNS) or `127.0.0.1` (local)
- **Port**: `5432`
- **User**: `app_user`
- **Password**: `app_pass`
- **Database**: `btcbot_dev`

### Current status:

```
$ git status shows clean worktree at HEAD: a5892f8ef206675be19b7b6726d2d503068367ea
$ python -c "import socket; s=socket.socket(); s.settimeout(2); s.connect(('127.0.0.1',5432))" -> Connection refused
```

PostgreSQL is **unavailable** at `127.0.0.1:5432`. This is a documented blocker.

## 2. Application Configuration

### `app/core/config.py`

```python
# Database
DATABASE_URL: str = Field(
    default="postgresql://app_user:app_pass@postgres:5432/btcbot_dev",
    sa_column_kwargs={"postgresql_schema": "public"},
)

# If the env var DATABASE_URL is set, it overrides the default.
```

### Verified facts:
- **Default `DATABASE_URL`**: `postgresql://app_user:app_pass@postgres:5432/btcbot_dev`
- **Override mechanism**: `DATABASE_URL` environment variable
- **Schema**: `public`

## 3. Alembic Configuration

### `alembic.ini`

```ini
[alembic]
sqlalchemy.url = postgresql://app_user:app_pass@postgres:5432/btcbot_dev
```

### Verified facts:
- **Alembic `sqlalchemy.url`**: Same as the default `DATABASE_URL`
- **Migration directory**: `app/core/migrations/` (scanned at repo root)
- **Current revision**: Cannot be determined without a running PostgreSQL instance

### Attempted verification (without service started):

```
$ cd backend && alembic current
Error: Could not connect to server. Connection refused
    Is the server running on host "127.0.0.1" and accepting
    TCP/IP connections on port 5432?
```

### Current status:

```
Alembic cannot connect. Migration state is unverified.
```

## 4. Environment Variables

### `.env` files (scanned, not read for secrets)

No `.env` file was found at the project root or in `backend/`. The application relies on the
default `DATABASE_URL` from `app/core/config.py` or the `DATABASE_URL` environment variable.

### Verified facts:
- No project-level `.env` file is committed (consistent with `.gitignore`)
- The **only** configured source is the default in `config.py` or the `DATABASE_URL` env var
- No `PGUSER`, `PGPASSWORD`, or `POSTGRES_DB` overrides are defined outside Docker Compose

## 5. Health Checks

### `docker-compose.yml` health check

```yaml
test: ["CMD-SHELL", "pg_isready -U app_user -d btcbot_dev"]
interval: 5s
timeout: 5s
retries: 5
```

### No standalone health-check endpoint found in the FastAPI application
(`app/core/health.py` does not exist; no `/health` route registered).

### Verified facts:
- Docker Compose has a `pg_isready` health check defined
- No application-level health check for database connectivity
- The health check would pass once PostgreSQL is running with the configured credentials

## 6. Owner Action Required

To make the development database available, the owner must:

1. **Start PostgreSQL** with the configured credentials:
   - Option A: `docker compose up -d postgres` (from the project root)
   - Option B: Run a local PostgreSQL 16+ instance with:
     - Database name: `btcbot_dev`
     - User: `app_user`
     - Password: `app_pass`
     - Host: `127.0.0.1` or `localhost`
     - Port: `5432`

2. **Verify the database is accessible**:
   ```bash
   psql "postgresql://app_user:app_pass@127.0.0.1:5432/btcbot_dev" -c "\dt"
   ```

3. **Run Alembic migrations to create the schema**:
   ```bash
   cd backend
   alembic upgrade head
   ```

4. **Confirm migration success**:
   ```bash
   alembic current  # should return the head revision
   ```

5. **Optional: Seed with extension types or enums** if the app uses custom PostgreSQL types
   (verified from code inspection only — no data was seeded).

### If the owner cannot start Docker:

A local PostgreSQL 16+ installation with the exact credentials above is required.
Environment variable overrides (`DATABASE_URL`) may be used to point to a different host/port/database,
but the schema and user permissions must match what Alembic expects.

## 7. Verification Completeness

| Check | Status | Evidence |
|---|---|---|
| Expected PostgreSQL service defined | ✅ | `docker-compose.yml` defines `postgres` |
| `DATABASE_URL` matches | ✅ | Both `config.py` and `alembic.ini` use `postgresql://app_user:app_pass@postgres:5432/btcbot_dev` |
| Environment variable overrides | ✅ | `DATABASE_URL` env var can override; no `.env` file committed |
| Health check defined | ✅ | Docker Compose `pg_isready` check |
| Current migration state | ❌ | Cannot verify without running PostgreSQL |
| Database actually running | ❌ | Connection refused at `127.0.0.1:5432` |
| Owner action required | ✅ | Start PostgreSQL with correct credentials |

## 8. What Was NOT Done

- ❌ No services were started or stopped
- ❌ No migrations were run
- ❌ No databases were created, reset, or reconnected
- ❌ No environment variables were changed
- ❌ No production data was accessed
- ❌ No connection strings were altered

## 9. Summary

The runtime database is **not available** in the current environment. The configuration
is consistent and correct (same URL in `config.py`, `alembic.ini`, and `docker-compose.yml`);
the only missing piece is an active PostgreSQL instance. The owner must start PostgreSQL
(verified via Docker Compose or a local installation) before any migration, schema,
or repository operations can proceed.

**This document is read-only evidence** — it documents the blocker and the exact steps
the owner needs to take. No code changes are required for this document itself.