# Smart Inventory Platform — System Overview

## Portal Address & Credentials

### Default Access (from fresh `docker compose up`)

| Service | URL |
|---------|-----|
| Web Portal (Nginx reverse proxy) | http://localhost:8088 |
| Django Admin | http://localhost:8088/admin/ |
| API Root | http://localhost:8088/api/ |
| Health Check | http://localhost:8088/api/health/ |
| Frontend Dev Server | http://localhost:5173 |
| Backend Direct | http://localhost:8000 |

### Demo Credentials

Root administrator (seeded automatically on first startup):

| Username | Password | Role |
|----------|----------|------|
| `admin` | `Admin123!` | Super Admin |

Additional staff users (seeded):

| Username | Password | Role |
|----------|----------|------|
| `incharge` | `Demo123!` | Store In-Charge |
| `approver` | `Demo123!` | Store Approver |
| `worker` | `Demo123!` | Store Worker |
| `manager` | `Demo123!` | Manager |

## Architecture

A Dockerized **modular monolith** built with:

| Layer | Technology |
|-------|-----------|
| Backend | Django 5.x + Django REST Framework |
| Frontend | React 18 + Vite (bundled for production) |
| Database | PostgreSQL 16 |
| Async Workers | Celery + Redis |
| Task Scheduler | Celery Beat |
| Reverse Proxy | Nginx |
| Secret Encryption | Fernet (cryptography package) |

### Docker Compose Services

| Service | Container | Purpose |
|---------|-----------|---------|
| `db` | postgres:16-alpine | Primary database with healthcheck |
| `redis` | redis:7-alpine | Celery broker + result backend, AOF persistence |
| `backend` | Django/Gunicorn | API server, runs `migrate` + `seed_demo` on startup |
| `celery_worker` | Celery worker | Background task processing |
| `celery_beat` | Celery beat | Scheduled task scheduler |
| `frontend` | Node/Vite dev server | React development server |
| `web` | nginx:1.27-alpine | Reverse proxy, TLS termination point |

### Directory Structure

```
backend/
  app/
    models.py          # ~70 models (all domains in single module)
    views.py           # All API views
    serializers.py     # DRF serializers
    services.py        # Business logic (org_for, post_stock_transaction, etc.)
    urls.py            # All URL routes
    tasks.py           # Celery tasks (snapshots, reorder checks, polling)
    tests.py           # 209 test cases
    admin.py           # Auto-registers all models
    management/commands/seed_demo.py  # Deterministic demo data seeder
  config/
    settings.py        # Django configuration
    celery.py          # Celery configuration
    urls.py            # Root URL configuration
    wsgi.py            # WSGI entry point
  Dockerfile           # Backend image
  requirements.txt     # Python dependencies
  entrypoint.sh        # Runs migrations + seed on startup

frontend/
  src/main.jsx         # Main React application
  package.json         # Node dependencies
  Dockerfile           # Production multi-stage build
  Dockerfile.dev       # Development Dockerfile
  nginx.prod.conf      # Production nginx config for static serving

infra/
  nginx.conf           # Reverse proxy configuration (dev)

docker-compose.yml          # Development deployment
docker-compose.prod.yml     # Production deployment
```

## Deployment

### From a Fresh System (No Previous Cache/Volumes)

```bash
# 1. Copy environment file and customize as needed
cp .env.example .env

# 2. Build and start all services
docker compose up -d --build

# 3. Verify all containers are healthy
docker compose ps

# 4. Test the health endpoint
curl http://localhost:8088/api/health/
# Expected: {"status":"ok","service":"smart-inventory-api"}
```

The system will automatically:
- Initialize the PostgreSQL database with all required tables
- Seed demo data (admin user, warehouses, items, stock levels)
- Apply database migrations
- Collect static files
- Start all background workers and schedulers

### Environment Variables (.env)

| Variable | Default | Description |
|----------|---------|-------------|
| `APP_PORT` | 8088 | Host port for nginx proxy |
| `DJANGO_SECRET_KEY` | (required) | Django secret key for sessions |
| `DJANGO_DEBUG` | 1 | Enable/disable Django debug mode |
| `DJANGO_ALLOWED_HOSTS` | localhost,127.0.0.1,web,backend | Allowed host headers |
| `CSRF_TRUSTED_ORIGINS` | http://localhost:8088 | CSRF trusted origins |
| `POSTGRES_DB` | smart_inventory | Database name |
| `POSTGRES_USER` | inventory | Database user |
| `POSTGRES_PASSWORD` | inventory | Database password |
| `POSTGRES_HOST` | db | Database host |
| `POSTGRES_PORT` | 5432 | Database port |
| `REDIS_URL` | redis://redis:6379/0 | Redis connection URL |
| `TIME_ZONE` | Asia/Dhaka | Application timezone |
| `DJANGO_EMAIL_BACKEND` | console | Email backend (use SMTP in prod) |
| `DEFAULT_FROM_EMAIL` | inventory@example.local | Default sender email |
| `EMAIL_ENCRYPTION_KEY` | (optional) | Fernet key for encrypting SMTP passwords |
| `SESSION_COOKIE_SECURE` | false | Set true for HTTPS production |
| `SESSION_COOKIE_AGE` | 10800 | Session lifetime in seconds (3 hours) |
| `SECURE_HSTS_SECONDS` | 31536000 | HSTS max-age (1 year) |

## Phases Completed

All 13 phases implemented and verified (209 tests pass):

| Phase | Name | Status |
|-------|------|--------|
| 00 | Engineering Foundation | PASSED |
| 01a–01e | Platform Core, Warehouse, Inventory, Barcode, Reporting | PASSED |
| 02 | Operational Workflow | PASSED |
| 03 | RFID | PASSED |
| 04 | BLE | PASSED |
| 05 | Integration & Automation | PASSED |
| 06 | Communication & Security | PASSED |
| 07 | Advanced Warehouse Operations | PASSED |
| 08 | AI / Inventory Intelligence | PASSED |
| 09 | Production Hardening | PASSED |
| 10 | Multi-Organization | PASSED |
| 11 | Reusable Platform Extraction | PASSED |
| 12 | Advanced Hardware / IoT | PASSED |

## Documentation

- `/odc/00-project/` — Vision, requirements, glossary, roadmap
- `/odc/01-architecture/` — System, application, database, hardware, inventory architecture
- `/odc/02-database/` — Schema, relationships, constraints, indexes
- `/odc/03-backend/` — Django structure, API conventions, service layer, testing
- `/odc/04-frontend/` — React architecture, localization, theme system
- `/odc/05-hardware/` — Barcode, QR, RFID, Bluetooth adapter specifications
- `/odc/06-rbac/` — Permissions, roles, scope model, workflow authorization
- `/odc/07-reporting/` — Dashboard engine, monthly snapshot, report engine
- `/odc/08-settings/` — Master settings, email settings, notification settings
- `/odc/09-phases/` — Phase 00–12 specifications
- `/odc/10-prompts/` — Phase implementation prompts
- `/odc/11-verification-prompts/` — Phase verification and fix prompts
- `AGENTS.md` — Agent instructions, invariants, workflow rules
- `DECISIONS.md` — ADR-001..015 architecture decision log
