# Setup

Two environments are covered: an Ubuntu development machine, and the CentOS 7
production VM. Read CLAUDE.md first — this file is the "how", not the "why".

---

## Ubuntu (development)

### Prerequisites

- Docker + Docker Compose (for Postgres and Redis only — Django and Vite run
  natively; see CLAUDE.md §2 for why)
- Python 3.12+ (Django 5.1 officially supports 3.10–3.13)
- Node.js 20+ and npm
- `poppler-utils` — only needed to convert the Bengali PDF smoke test to PNG
  for visual/CI inspection (`sudo apt install poppler-utils`). WeasyPrint
  itself needs no system packages at all — see "WeasyPrint" below.

### Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env   # adjust if your ports differ
```

Bring up Postgres/Redis and migrate from the repo root:

```bash
make up       # docker compose up -d, waits for postgres to accept connections
make migrate
make run      # http://localhost:8000
```

### Frontend

```bash
cd frontend
npm install
```

```bash
make front    # http://localhost:8400, proxies /api and /admin to :8000
```

### Demo data

```bash
make demo     # up + migrate + seed_demo
```

Logs in as `admin`, `incharge_dhaka`, `approver_dhaka`, `viewer_unit1`, or
`viewer_dmd`, all with password `demo1234`. `seed_demo` refuses to run unless
`DEBUG=True` and is safe to re-run (idempotent).

### Running tests

```bash
make test     # backend: pytest
cd frontend && npm test   # frontend: vitest
make lint     # ruff check .
```

### WeasyPrint

As of WeasyPrint 53+ (this project pins `>=69.0,<70.0`), it no longer depends
on Pango, Cairo, or GDK-Pixbuf — it's pure Python (fonttools + pydyf +
Pillow), installable from a wheel with `pip install weasyprint` and nothing
else. This is a meaningful simplification versus older guidance (including
CLAUDE.md's own working assumption going into Phase 0) that assumed a
Pango-based system dependency chain. Bengali conjunct shaping was verified
correct in Phase 0 (`apps/reports/management/commands/render_pdf_smoke_test.py`)
using only the bundled `Noto Sans Bengali` font — see
`apps/reports/pdf/base.css`.

The only *additional* system package needed in this project is
`poppler-utils`, and only because the smoke-test command converts the
rendered PDF to PNG via `pdftoppm` for easy visual/CI inspection — production
report generation only ever needs the PDF, not the PNG.

---

## CentOS 7 (production)

CentOS 7 reached end-of-life in June 2024. It is documented here because
that is the target VM, not as an endorsement — flag this to whoever owns the
infrastructure decision if there is any latitude to move to a supported OS
or a container-only deployment.

### Python

CentOS 7 ships Python 3.6, far too old for Django 5.x (requires 3.10+).
Options, in order of preference:

1. **Container-only deployment.** Run the `backend` service from
   `docker-compose.yml` in production too, so the VM's system Python is
   irrelevant. This sidesteps the whole problem and is the recommended path.
2. If a native (non-containerized) install is required: build Python 3.12
   from source, or use a third-party repo (IUS, SCL) that still publishes
   builds for CentOS 7. Do not attempt to replace the system `python`
   binary — install as `python3.12` alongside it.

### PostgreSQL client libraries

`psycopg[binary]` bundles its own `libpq`, so no system `postgresql-devel`
package is required either for the native-Python path or the container path.

### WeasyPrint / poppler-utils

Same story as Ubuntu: WeasyPrint itself needs no system packages. For
`poppler-utils` on CentOS 7, the base repos are old enough that EPEL is
usually needed:

```bash
yum install epel-release
yum install poppler-utils
```

(Again, this is only for PNG conversion in the smoke-test command — not
needed for production PDF report generation itself.)

### Fonts

`Noto Sans Bengali` is bundled in the repo
(`backend/static/fonts/`, `frontend/public/fonts/`) and self-hosted — the
system does not need any Bengali-capable font installed, which matters for
an air-gapped government deployment (CLAUDE.md §11).

### Caddy

Production runs everything (Django, the built frontend, Postgres, Redis)
behind Caddy in Docker Compose, per CLAUDE.md §2 — same-origin, so none of
the CSRF/CORS dev-proxy considerations in `config/settings/dev.py` apply;
`config/settings/prod.py` expects `ALLOWED_HOSTS` to be set explicitly via
the environment.
