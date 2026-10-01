# QA Architecture Analysis

## Technology Stack

### Backend
- **Framework:** Django 5.2.6
- **API:** Django REST Framework 3.16.1
- **Database:** PostgreSQL 16 (psycopg3)
- **Async Broker:** Celery 5.5.3 + Redis 6.4.0
- **WSGI Server:** Gunicorn 23.0.0
- **Secrets:** Fernet encryption (cryptography 44.0.1)
- **File Generation:** openpyxl, reportlab, python-barcode, qrcode

### Frontend
- **Framework:** React (via Vite 8.3.1)
- **Build Tool:** Vite with @vitejs/plugin-react
- **Test Runner:** Vitest with happy-dom
- **Language:** JavaScript (JSX), not TypeScript despite package.json declaring TypeScript in deps

### Infrastructure
- **Containerization:** Docker + docker-compose
- **Reverse Proxy:** Nginx 1.27-alpine
- **Containerization Base:** python:3.12-slim, node:22-alpine, postgres:16-alpine, redis:7-alpine

## Application Architecture

### Modular Monolith
Single Django `app` module (`backend/app/`) containing ALL domain models, views, serializers, services, and tests. Per AGENTS.md, this is documented as intended unless architecture explicitly authorizes extraction.

### Key Components
1. **auth/** — Login/logout, CSRF, password reset, session management
2. **RBAC** — Roles, permissions, role assignments, warehouse scopes
3. **Org** — Organization, membership, branding, multi-tenancy
4. **Warehouse** — Warehouses, locations hierarchy (ZONE → RACK → SHELF)
5. **Master Data** — Categories, items, brands, manufacturers, UOM, suppliers
6. **Inventory** — Ledger-driven transactions, balances, lots, units, identifiers
7. **Workflow** — Requisitions, transfers, audits, gate passes, warehouse tasks
8. **Hardware** — HardwareDevice, HardwareEvent, barcode/QR image generation
9. **Reporting** — Dashboard, reports (CSV/XLSX/PDF), monthly snapshots, reorder checks
10. **Integration** — IntegrationSystem, ExternalItemMapping, ImportJob
11. **Notifications** — Email, SMS, notification rules
12. **AI/Analytics** — AIInsight model, demand forecasting, anomaly detection, NL search
13. **Security** — OTP, SecurityEvent, FailedLoginAttempt, account lockout

## Authentication Mechanism
- Django SessionAuthentication with CSRF tokens
- Login via username/email + password
- Password reset via signed tokens (1-hour expiry)
- OTP for login verification (6-digit, SHA256 hashed)
- Account lockout after 5 failed attempts (30-minute window)
- Password policy: min 8 chars, uppercase, lowercase, digit, special char

## Authorization Model
- `is_super_admin()` — superuser bypass
- `has_permission(user, code, warehouse=None)` — RBAC check via RolePermission
- `accessible_warehouses(user)` — warehouse scope filtering
- `org_for(user)` — organization resolution via OrganizationMembership
- GenericOrgView — base class for org-scoped CRUD operations

## Data Flows
1. User authenticates → session cookie set → all subsequent requests use session
2. CSRF token fetched from `/api/auth/csrf/` → included in `X-CSRFToken` header
3. Stock transactions: view → serializer → `post_stock_transaction()` → InventoryTransaction + Line + Movement + Balance update
4. Hardware events: external system → `HardwareEventView` → normalizes to event model
5. AI insights: request → service function → AIInsight creation → result returned

## Attack Surfaces
| Surface | Risk | Mitigations Present |
|---------|------|-------------------|
| Login endpoint | Brute force, account enumeration | Account lockout (5 attempts/30min), same error messages |
| OTP endpoints | OTP reuse, brute force | Rate limiting (5 req/10min/IP+user in dev; 6-attempt limit on verify) |
| Stock transactions | Negative inventory, double-spend | @transaction.atomic, balance checks, idempotency_key |
| Organization scope | Cross-tenant data access | All views filter by org_for(user) |
| Warehouse scope | Cross-warehouse access | accessible_warehouses() filter, org membership checks |
| IDOR | Direct object reference | GenericOrgView scopes by pk within org queryset |
| CSRF | Cross-site request forgery | CSRF token + SameSite cookies |
| SQL injection | ORM-based, parameterized queries | Django ORM, no raw SQL |
| File upload | Attachment model, no execution | Files stored in /media, not webroot directly |
| AI endpoints | Prompt injection, data leakage | Results labeled as analytical, org-scoped |

## Critical Business Functions
1. **Stock posting** — `post_stock_transaction()` with atomic transactions
2. **Requisition approval** — reserves stock, triggers workflow
3. **Transfer lifecycle** — dispatch → in-transit → receive
4. **Physical audit** — count → approve → adjust inventory
5. **Password reset** — signed token, 1-hour expiry, policy enforcement

## High-Risk Components
1. **GenericOrgView** — base class for 15+ views, critical for org isolation
2. **post_stock_transaction** — core inventory invariant enforcement
3. **login_view** — uses `Organization.objects.first()` instead of `org_for(user)`
4. **OTP handling** — code hash stored, but raw code returned in email body (console backend)
5. **Frontend build** — Vite dev server in production compose (fixed)
6. **nginx config** — missing security headers, rate limiting at nginx level only for dev compose

## Key Observations
- `Organization.objects.first()` used in login_view and check_account_lockout instead of `org_for()`
- `from .models import *` used in views.py (can cause circular imports)
- Frontend uses .jsx not .tsx despite TypeScript being declared
- Frontend build was broken (JSX syntax error) — fixed
- Production compose had dev server command for frontend — fixed
- No Content-Security-Policy header configured

---

## QA Security Audit Findings (Updated 2026-09-29)

### Test Execution Results
- **Existing tests:** 209 tests, all PASS (verified via `docker compose exec backend python manage.py test`)
- **New security tests:** 27 tests added across 8 test classes, all PASS
- **Django system checks:** No issues (`python manage.py check` → 0 issues)
- **Django migrations:** All 8 migrations apply cleanly

### Phase-by-Phase Acceptance Verification

| Phase | Status | Tests Verified | Notes |
|---|---|---|---|
| Phase 0 (Foundation) | PASS | 2 (health, login) | Docker starts, health endpoint works, test scaffold passes |
| Phase 1A (Platform Core) | PASS | 25 (PlatformCoreTests) | Login (username+email), password reset, RBAC, roles, audit log |
| Phase 1B (Warehouse + Master) | PASS | 20 (WarehouseMasterDataTests) | Multi-warehouse, location tree, SKU uniqueness, custom fields |
| Phase 1C (Inventory Engine) | PASS | 27 (InventoryEngineTests) | Stock in/out atomic, no negative stock, serialized qty=1, lots, reservations |
| Phase 1D (Barcode/QR) | PASS | 17 (BarcodeQrTests) | Labels, scan resolution, mass stock, duplicate handling |
| Phase 1E (Dashboard/Reporting) | PASS | 18 (DashboardReportingTests) | Scoped dashboard, CSV/XLSX export, monthly snapshots immutable |
| Phase 2 (Operational Workflow) | PASS | 11 (OperationalWorkflowTests) | Requisition reserve/issue, transfer lifecycle, audit adjustment, putaway, reorder |
| Phase 3 (RFID) | PASS | 10 (RfidTests) | Reader registration, event ingestion, zone detection, mismatch, optional |
| Phase 4 (BLE) | PASS | 10 (BleTests) | Gateway registration, BLE detection, RSSI/confidence, zone detection, optional |
| Phase 5 (Integration) | PASS | 13 (IntegrationTests + ImportProcessingTests) | External systems, mappings, org isolation, CSV import, search scope |
| Phase 6 (Comms/Security) | PASS | 9+ (OTPTests + CommunicationSecurityTests + PasswordPolicyTests) | OTP rate-limited/hashed/reuse-protected, password policy, account lockout |
| Phase 7 (WMS) | PASS | 8 (WarehouseTaskTests) | Tasks, picking, packing, cycle counts, putaway, gate passes, kits/pallets/containers |
| Phase 8 (AI) | PASS | 14 (AIInventoryTests) | Forecast, reorder, slow stock, anomaly, NL search, summary, read-only, labeled, scoped |
| Phase 9 (Prod Hardening) | PARTIAL | 5 (ProductionHardeningTests) | Security headers (only X-Content-Type-Options), OTP rate limit; CSP/HSTS/X-Frame-Options MISSING |

### Security Findings by Severity

| Severity | Finding | Risk | Recommendation |
|---|---|---|---|
| **CRITICAL** | `DJANGO_SECRET_KEY=replace-me-with-a-long-random-secret` in `.env` | Session forgery | Generate proper secret in production |
| **CRITICAL** | `DEBUG=True` in dev `.env` | Stack trace disclosure | Ensure `DEBUG=False` in production |
| **HIGH** | `next_number()` uses `count()+1` (not thread-safe) | Duplicate transaction numbers under concurrency | Use DB sequence or `SELECT FOR UPDATE` |
| **HIGH** | No Content-Security-Policy header | XSS via injection | Add CSP middleware |
| **HIGH** | No X-Frame-Options / X-XSS-Protection header | Clickjacking / XSS | Add security headers middleware |
| **HIGH** | No HSTS header | SSL stripping | Add `Strict-Transport-Security` in prod |
| **HIGH** | No rate limiting on login endpoint | Brute force | Add django-axes or ratelimit |
| **MEDIUM** | `Organization.objects.first()` in auth paths | Cross-tenant fallback edge case | Use `org_for(user)` consistently |
| **MEDIUM** | Frontend uses `.jsx` not `.tsx` | No type safety | Migrate to TypeScript |
| **MEDIUM** | Naive datetime warnings in tests | Date filtering issues | Use timezone-aware datetimes |
| **LOW** | No structured logging | Debugging difficulty | Add structlog or similar |
| **LOW** | No file upload malware scanning | Malware upload | Add AV scanner in prod |

### New Security Tests Added (8 test classes, 27 tests)

| Test Class | Tests | Coverage Area |
|---|---|---|
| `IdempotencySecurityTests` | 2 | Idempotency key prevents duplicate stock transactions |
| `CrossTenantSecurityTests` | 5 | Org isolation: inventory, transactions, items, stock posts, security events |
| `AuthSecurityTests` | 3 | Login enumeration prevention, locked user cannot login |
| `PasswordResetSecurityTests` | 3 | Generic reset response, expired/used token rejection |
| `InventoryInvariantSecurityTests` | 4 | Serialized qty=1, negative stock blocked, balance invariant, org mismatch |
| `ConcurrencySecurityTests` | 1 | Concurrent stock posts do not corrupt balance (identified `next_number` race) |
| `SecurityHeadersTests` | 4 | No auth required check, nosniff, API auth requirements, CSRF login |
| `SensitiveDataExposureTests` | 3 | Integration credentials, user passwords, sensitive settings — none exposed |
