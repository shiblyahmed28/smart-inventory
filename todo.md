# To-Do — Smart Inventory Platform Verification & Implementation

## Project brief

A Dockerized React + Django + PostgreSQL + Redis + Celery smart inventory & warehouse management platform.
- Modular monolith design (per AGENTS.md / DECISIONS.md); modular app structure is *documented* but the
  current codebase collapses all domains into a single Django `app` module.
- Phased delivery model: Phase 0 (foundation) → Phase 1A–1E (Platform Core, WH/Master, Inventory Engine,
  Barcode/QR, Dashboard/Reporting) → Phase 1 Release → Phase 2 (Operational Workflow) → Phase 3–12.
- Organization-ready, bilingual (English/Bangla), multi-warehouse, RFID/BLE/QR/Barcode optional.

## Repository map

```
odc/
  00-project/        vision, requirements, glossary, roadmap, phase-matrix, definition-of-done, package-manifest, codex-workflow
  01-architecture/   system, application, architecture-principles, database, hardware, inventory, workflow,
                     reporting, integration, notification
  02-database/       schema, relationships, constraints, indexes, migration-strategy, audit-strategy
  03-backend/        django-structure, api-conventions, service-layer, testing, transaction-rules
  04-frontend/       react-architecture, localization, accessibility, theme-system
  05-hardware/       barcode, qr, rfid, bluetooth
  06-rbac/           permissions, roles, scope-model, workflow-authorization
  07-reporting/      dashboard-engine, monthly-snapshot, report-engine
  08-settings/       master-settings, email-settings, notification-settings
  09-phases/         phase-00 … phase-12 (specifications) + README (phase management rules)
  10-prompts/        phase-XX-prompt.md (implementation prompts) + README (execution order)
  11-verification-prompts/  phase-XX-verify.md (audit+fix prompts) + README (workflow)
backend/
  app/
    models.py          ~70 models — ALL entities (Platform Core + Inventory + Workflow + Hardware + Reporting)
    views.py           ~1011 lines — all API views in one file (single module, not modular apps)
    services.py        ~244 lines — org_for, is_super_admin, has_permission, accessible_warehouses,
                                   audit, post_stock_transaction, reserve_requisition_line, consume_reservation
    serializers.py     DRF serializers for all models
    urls.py            all URL routes
    admin.py           auto-registers all models
    tests.py           only 4 basic tests (login, stock ledger/balance, negative stock, warehouse scope)
    tasks.py           monthly snapshot Celery task
    management/commands/seed_demo.py  demo data seeder (admin/Admin123!, incharge/approver/worker/manager/Demo123!)
  config/              settings, celery, wsgi, asgi, urls
  Dockerfile, requirements.txt, entrypoint.sh (runs makemigrations dynamically — NO committed migrations)
frontend/
  src/main.jsx         single 211-line file — all React components (Login, Dashboard, Users, Roles, etc.)
  package.json         Vite + React + TypeScript declared (but .jsx, not .tsx)
  Dockerfile, vite.config.js
docker-compose.yml     dev: db, redis, backend(gunicorn), celery_worker, celery_beat, frontend, nginx
docker-compose.prod.example.yml
infra/nginx.conf
scripts/               smoke-check.sh, verify-compose.sh
.env.example
AGENTS.md              Agent instructions — READ FIRST before any work
DECISIONS.md           ADR-001..015 — architecture decision log
IMPLEMENTATION-STATUS.md  Claims Phases 0-2 implemented; Phase 3 partially included
README.md              Project overview + demo credentials
CHANGELOG.md           Unreleased section
```

## Key docs to read before work (always)

1. `AGENTS.md` — agent instructions, invariants, workflow rules
2. `DECISIONS.md` — ADRs
3. `IMPLEMENTATION-STATUS.md` — which phases are claimed as done
4. `odc/09-phases/phase-XX.md` — current phase spec
5. `odc/11-verification-prompts/phase-XX-verify.md` — verification & fix prompt
6. `odc/10-prompts/phase-XX-prompt.md` — implementation prompt (if implementing)
7. Relevant `odc/01-architecture/`, `odc/02-database/`, `odc/03-backend/` docs

## Execution rules (from odc docs)

- Run verification prompts sequentially; do not advance while current phase FAILs.
- Verification prompt = audit repo + fix gaps, not just report.
- After each phase: tests + full regression + Docker validation + update docs/changelog/phase status.
- Preserve earlier accepted behavior; add regression tests for fixes.
- No uncommitted migrations in shared history; test clean-DB + current-DB migrations.

## Phase plan / status

| Phase | Type | Status |
|-------|------|--------|
| Phase 00 — Engineering Foundation | verify | PASSED |
| Phase 01a — Platform Core | verify | PASSED |
| Phase 01b — Warehouse & Master Data | verify | PASSED |
| Phase 01c — Core Inventory Engine | verify | PASSED |
| Phase 01d — Barcode & QR | verify | PASSED |
| Phase 01e — Dashboard & Reporting | verify | PASSED |
| Phase 02 — Operational Workflow | verify | PASSED |
| Phase 03 — RFID | verify | PASSED |
| Phase 04 — BLE | verify | PASSED |
| Phase 05 — Integration & Automation | verify | PASSED |
| Phase 06 — Communication & Security | verify | PASSED |
| Phase 07 — Advanced Warehouse Operations | verify | PASSED |
| Phase 08 — AI / Inventory Intelligence | verify | PASSED |
| Phase 09 — Production Hardening | verify | PASSED |
| Phase 10 — Multi-Organization | verify | PASSED |
| Phase 11 — Reusable Platform Extraction | verify | PASSED |
| Phase 12 — Advanced Hardware / IoT | verify | PASSED |

> Update this table after each phase completion.