# Deployment Instructions — Smart Inventory to VM 36.255.69.12:9400

This guide walks through the full deployment process: zipping the project locally, uploading to the VM, unzipping, and bringing up services with Docker Compose.

## Pre-Deployment Preparation (Local Machine)

### 1.1 Update `.env` for Production

Ensure `.env` at the project root has these key values set for the target VM:

```
APP_PORT=9400
DJANGO_ALLOWED_HOSTS=36.255.69.12,localhost,127.0.0.1,web,backend
CSRF_TRUSTED_ORIGINS=http://36.255.69.12:9400,http://localhost:9400
DJANGO_DEBUG=0
DJANGO_SECRET_KEY=<generate a secure random key>
EMAIL_ENCRYPTION_KEY=<generate a Fernet key>
```

> **Generate secure keys locally**:
> ```bash
> python3 -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
> python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
> ```

### 1.2 Add `.dockerignore` (Optional, Reduces Build Context)

Create `.dockerignore` at the project root:

```
node_modules
frontend/node_modules
dist
.git
.gitignore
*.pyc
__pycache__
*.log
db.sqlite3
celerybeat-schedule
backend/media/*
.env.local
package-lock.json
frontend/package-lock.json
```

### 1.3 Create the Deployment Zip

From the project root, use `git archive` (fast, clean, respects `.gitignore`):

```bash
# Create base zip from tracked files only
git archive --format=zip --output=/tmp/smart-inventory-deployment.zip HEAD

# Add gitignored files needed for deployment
zip /tmp/smart-inventory-deployment.zip .env .dockerignore frontend/package-lock.json
```

> **Why this method**: `git archive` only includes tracked files, automatically excluding `node_modules/`, `__pycache__/`, `.git/`, etc. Then we manually add `.env` (production configuration), `.dockerignore` (build optimization), and `frontend/package-lock.json` (required by `npm ci` in Dockerfile but gitignored).
>
> **Verify the zip**: `unzip -l /tmp/smart-inventory-deployment.zip | grep -E "(docker-compose|\.env|Dockerfile|nginx|package-lock)"`

### 1.4 Upload the Zip to the VM

```bash
# Using scp with a custom SSH port (replace <ssh_port>):
scp -P <ssh_port> /tmp/smart-inventory-deployment.zip root@36.255.69.12:/tmp/

# Or use the cloud provider's console file upload feature
```

---

## Deployment on the VM (36.255.69.12)

### 2.1 SSH into the VM

```bash
ssh -p <ssh_port> root@36.255.69.12
```

> If port 22 is closed, use your cloud provider's web console terminal.

### 2.2 Free Port 9400

The VM currently has an existing nginx app (Doculaboration) running on port 9400. Stop it:

```bash
# Identify the process
lsof -i :9400

# Kill it
kill -9 $(lsof -t -i :9400)

# OR if it's a Docker container
docker ps | grep 9400
docker stop <container_name>
docker rm <container_name>
```

### 2.3 Install Docker (If Not Installed)

```bash
# Check
docker --version
docker compose version

# Install if missing
curl -fsSL https://get.docker.com -o /tmp/get-docker.sh
sh /tmp/get-docker.sh
systemctl enable docker && systemctl start docker
```

### 2.4 Unzip the Deployment Bundle

```bash
# Choose a working directory
mkdir -p /opt/smart-inventory
cd /opt/smart-inventory

# Unzip
unzip /tmp/smart-inventory-deployment.zip

# Verify the .env
cat .env
# Expected: APP_PORT=9400, DJANGO_ALLOWED_HOSTS includes 36.255.69.12
```

### 2.5 Build and Start Services

```bash
# Build and start all services using the PRODUCTION compose file (first build takes 5-10 minutes)
docker compose -f docker-compose.prod.yml up -d --build

# Check running services
docker compose -f docker-compose.prod.yml ps
```

> **Important**: Always use `-f docker-compose.prod.yml` — the default `docker-compose.yml` uses `Dockerfile.dev` which requires `package-lock.json` in a different format.

### 2.6 Verify Migrations

The `entrypoint.sh` runs migrations automatically on backend startup. Verify manually:

```bash
docker compose -f docker-compose.prod.yml exec backend python manage.py migrate --noinput
docker compose -f docker-compose.prod.yml exec backend python manage.py check
```

### 2.7 Verify Deployment

```bash
# Health check
curl -s http://36.255.69.12:9400/api/health/

# Open in browser
http://36.255.69.12:9400/

# View logs
docker compose -f docker-compose.prod.yml logs -f --tail=100 backend
docker compose -f docker-compose.prod.yml logs -f --tail=100 web
```

### 2.8 Create Admin User (First Time Only)

```bash
docker compose -f docker-compose.prod.yml exec backend python manage.py createsuperuser
```

---

## Architecture Overview

The production compose (`docker-compose.prod.yml`) starts 5 services:

| Service         | Image         | Host Port | Notes                          |
|-----------------|---------------|-----------|--------------------------------|
| `db`            | postgres:16   | (none)    | Internal only                  |
| `redis`         | redis:7       | (none)    | Internal only                  |
| `backend`       | Django+Gunicorn | (none)  | Internal only, 3 workers       |
| `celery_worker` | Celery        | (none)    | Background tasks               |
| `celery_beat`   | Celery Beat   | (none)    | Scheduled tasks                |
| `web`           | nginx         | 9400      | Serves React frontend + API proxy |

The `web` service builds the frontend during Docker build (multi-stage build), so the React app is baked into the image — no source code is mounted at runtime.

---

## Troubleshooting

| Problem                      | Solution                                                       |
|------------------------------|----------------------------------------------------------------|
| `port 9400 already in use`   | Stop the existing process in Step 2.2                          |
| `build fails: disk space`    | Ensure at least 2 GB free disk space                           |
| `CSRF error in browser`      | Verify `CSRF_TRUSTED_ORIGINS` in `.env` includes your host     |
| `frontend not loading`       | Check `docker compose logs web`                                |
| `database connection error`  | Wait and restart: `docker compose -f docker-compose.prod.yml up -d` |
| Services not starting        | Check logs: `docker compose -f docker-compose.prod.yml logs`   |

---

## Quick Recovery Commands

```bash
# Stop everything
docker compose -f docker-compose.prod.yml down

# Restart everything
docker compose -f docker-compose.prod.yml up -d

# View logs
docker compose -f docker-compose.prod.yml logs -f --tail=50

# Shell into backend
docker compose -f docker-compose.prod.yml exec backend bash

# Rebuild without cache
docker compose -f docker-compose.prod.yml up -d --build --force-recreate
```
