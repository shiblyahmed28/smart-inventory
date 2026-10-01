# Smart Inventory & Warehouse Management Platform

A Dockerized React + Django + PostgreSQL + Redis + Celery smart inventory platform.

## Current runnable baseline
This package is a **full functional Phase-1/Phase-2-oriented baseline** with working core software and extension points for later RFID/BLE/vendor integrations. It is suitable for local evaluation and iterative hardening.

### Included working areas
- Authentication with username/email login
- User profile and password-reset foundation
- Login/session history and forced logout foundation
- RBAC, roles, permissions and warehouse scope
- Multiple warehouses and dynamic location hierarchy
- Category, item type, item/SKU, brand, manufacturer and supplier masters
- UOM and conversion foundation
- Bulk, lot and serialized inventory models
- OID and parent/sub-ID inventory units
- Barcode/QR identifiers and image endpoints
- Opening stock, stock-in, stock-out, return, adjustment
- Inventory ledger and balances
- On-hand / reserved / available quantities
- Requisition and reservation foundation
- Warehouse transfer lifecycle foundation including IN_TRANSIT
- Physical audit model/workflow foundation
- Reorder policy
- Dashboard and inventory report exports (CSV/XLSX/PDF)
- Monthly snapshot task
- English/Bangla UI foundation
- Spectrum/Default/Light/Dark themes
- Master Settings and email configuration foundation
- Notifications foundation
- RFID/BLE generic hardware device/event layer and simulation
- Advanced search endpoint
- Docker Compose with PostgreSQL, Redis, Django, Celery, Celery Beat and Nginx

## Demo credentials
```text
admin / Admin123!

incharge / Demo123!
approver / Demo123!
worker / Demo123!
manager / Demo123!
```

## Start
```bash
cp .env.example .env
docker compose up -d --build
docker compose ps
```
Open:
```text
http://localhost:8088
```

Django admin:
```text
http://localhost:8088/admin/
```

## Important scope
This is not a claim that vendor-specific RFID/BLE integrations or every long-term Phase 3–12 feature is production-finished. Those depend on the selected physical hardware and subsequent hardening. The software has generic adapter/event structures so those features can be added without replacing the inventory engine.

## Documentation
See `/odc` for product, architecture, database, UI, hardware and phase specifications.
See `/odc/11-verification-prompts` for phase-by-phase audit/fix prompts.
