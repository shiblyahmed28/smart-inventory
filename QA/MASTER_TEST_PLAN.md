# QA Master Test Plan

## 1. Test Strategy Overview

### 1.1 Quality Objectives
- **Functional Correctness:** All inventory invariants, workflow state machines, and business rules must behave correctly under happy-path, validation-failure, and edge-case conditions.
- **Security:** Authentication, authorization, tenant isolation, and data protection must be enforced at the backend layer (Django), not merely at the React UI layer.
- **Data Integrity:** Stock transactions must be atomic, immutable once posted, and invariant-preserving (no negative stock, `available = on_hand - reserved`).
- **Concurrency Safety:** Concurrent stock operations must not produce phantom inventory or balance corruption.
- **Operational Resilience:** The system must function without hardware (barcode/QR/RFID/BLE), and hardware integrations must use adapter/event patterns.

### 1.2 Test Pyramid

| Layer | Tool | Scope | Target Coverage |
|---|---|---|---|
| Unit (Services) | Django `TestCase` | `services.py` functions, invariants, helpers | 100% of service functions |
| API Integration | Django REST `APIClient` | All `/api/*` endpoints via HTTP | 100% of endpoints |
| RBAC/Scope | `APIClient` + role fixtures | Permission enforcement, org & warehouse scope | All protected endpoints |
| Concurrency | `threading` + `TestCase` | Race conditions on stock reservations | Critical paths |
| End-to-End | `smoke-check.sh` (curl) | Login → dashboard flow | Smoke (critical path) |
| Frontend | Vitest + happy-dom | React component rendering | Unit tests for components |

### 1.3 Test Data Strategy
- All tests use isolated Django `TestCase` classes with per-test `setUp()` fixtures.
- Each test class creates its own `Organization`, `User` (superuser), `Warehouse`, and base master data.
- No cross-test pollution — `TestCase` wraps each method in a transaction that is rolled back.
- Demo data seeding (`seed_demo.py`) is used only for integration/smoke tests, not unit tests.

### 1.4 Test Execution
- **Command:** `docker compose exec backend python manage.py test`
- **Test DB:** PostgreSQL `test_smart_inventory` (auto-created/destroyed)
- **Parallelization:** Sequential (tests are I/O-heavy with DB setup overhead)
- **Current result:** 209 tests, all passing

### 1.5 Definition of Done (per feature)
A feature is considered **QA Complete** when it has automated tests for:
1. Happy path (valid input → correct response/state change)
2. Validation failures (invalid/missing input → 400/422)
3. Authorization failures (missing permission → 403)
4. Warehouse scope failures (accessing wrong warehouse → 403)
5. Organization scope failures (cross-tenant access → 400/403)
6. Duplicate/retry behavior (idempotency → same response, no duplicate state)
7. Transaction integrity (atomicity, rollback on failure)
8. Regression (previously fixed bugs stay fixed)

---

## 2. Test Coverage Matrix

### 2.1 Existing Test Classes Coverage

| Test Class | Test Count | Coverage Area | Status |
|---|---|---|---|
| `InventoryCoreTests` | 4 | Login, stock ledger, negative stock, warehouse scope | PASS |
| `InventoryEngineTests` | 27 | Opening/receipt/issue, serialized, lot, reservations, idempotency, transactions | PASS |
| `PlatformCoreTests` | 25 | Users, roles, permissions, org settings, RBAC, sessions | PASS |
| `WarehouseMasterDataTests` | 20 | Warehouses, locations, categories, items, UOM, custom fields | PASS |
| `BarcodeQrTests` | 17 | Labels, barcode/QR generation, scan resolution, bulk stock | PASS |
| `DashboardReportingTests` | 18 | Dashboard KPIs, reports (CSV/XLSX), monthly snapshots, exports | PASS |
| `OperationalWorkflowTests` | 11 | Requisitions, transfers, audits, putaway, reorder, cycle counts | PASS |
| `RfidTests` | 10 | RFID device registration, events, location detection, mismatches | PASS |
| `BleTests` | 10 | BLE gateway registration, events, RSSI, zone detection | PASS |
| `IntegrationTests` | 9 | Integration systems, external mappings, org isolation, imports | PASS |
| `AdvancedSearchTests` | 5 | Query search, warehouse/org scope, auth enforcement | PASS |
| `ImportProcessingTests` | 4 | CSV import success, mixed results, failure, idempotency | PASS |
| `WarehouseTaskTests` | 8 | Task CRUD, picking lists, packing, kits, pallets, cycle counts, gate passes | PASS |
| `OTPTests` | 9 | Email OTP, hashing, expiration, reuse, attempt limit, invalidation | PASS |
| `GatePassTests` | 11 | Creation, approval, workflow, audit trail, scope enforcement | PASS |
| `PasswordPolicyTests` | 3 | Weak/strong password validation, reset policy enforcement | PASS |
| `CommunicationSecurityTests` | 4 | Security events, account lockout, org scope | PASS |
| `AIInventoryTests` | 14 | Forecasting, reorder, slow stock, anomaly, NL search, summary, dismiss, audit, scope | PASS |
| `ProductionHardeningTests` | 5 | OTP rate limit, health, security headers, concurrency | PASS |
| `MultiOrgIsolationTests` | 3 | Cross-org warehouse/gate-pass/inventory blocking | PASS |
| `PlatformSeparationTests` | 2 | Platform-core service independence, settings org scope | PASS |
| `HardwareHealthTests` | 3 | Device health, offline detection, event failure isolation | PASS |
| **Total** | **209** | | **PASS** |

### 2.2 Test Coverage by Requirement Category

| Category | Requirement | Happy Path | Validation | Authorization | Scope | Duplicate/Retry | Transaction | Regression |
|---|---|---|---|---|---|---|---|---|
| Authentication | Login (username) | ✅ | ✅ | — | — | — | — | ✅ |
| Authentication | Login (email) | ✅ | ✅ | — | — | — | — | ✅ |
| Authentication | Logout | ✅ | — | — | — | — | — | ✅ |
| Authentication | CSRF | ✅ | — | — | — | — | — | ✅ |
| Authentication | Password reset request | ✅ | ✅ | — | — | — | — | ✅ |
| Authentication | Password reset confirm | ✅ | ✅ | — | — | — | — | ✅ |
| Authentication | OTP request | ✅ | ✅ | — | — | — | — | ✅ |
| Authentication | OTP verify | ✅ | ✅ | — | — | ✅ (reuse) | — | ✅ |
| Authentication | OTP rate limiting | ✅ | — | — | — | ✅ | — | ✅ |
| Authentication | Account lockout (5 fails) | ✅ | — | — | — | — | — | ✅ |
| Authentication | Password policy (8+ chars, mixed) | ✅ | ✅ | — | — | — | — | ✅ |
| Authorization | Permission check (RBAC) | ✅ | — | ✅ | ✅ | — | — | ✅ |
| Authorization | Super admin bypass | ✅ | — | ✅ | — | — | — | ✅ |
| Authorization | Role CRUD | ✅ | ✅ | ✅ | — | — | — | ✅ |
| Authorization | Permission CRUD | ✅ | ✅ | ✅ | — | — | — | ✅ |
| Authorization | Role assignment CRUD | ✅ | ✅ | ✅ | — | — | — | ✅ |
| Inventory | Opening stock | ✅ | — | ✅ | ✅ | — | ✅ | ✅ |
| Inventory | Stock receipt | ✅ | — | ✅ | ✅ | — | ✅ | ✅ |
| Inventory | Stock issue | ✅ | ✅ (negative) | ✅ | ✅ | — | ✅ | ✅ |
| Inventory | Serialized tracking | ✅ | — | ✅ | ✅ | ✅ (dup) | ✅ | ✅ |
| Inventory | Lot tracking | ✅ | — | ✅ | ✅ | — | ✅ | ✅ |
| Inventory | Idempotency key | 🚧 (migration) | — | ✅ | ✅ | ✅ | ✅ | ✅ |
| Inventory | Negative stock blocked | ✅ | ✅ | — | — | — | ✅ | ✅ |
| Inventory | available = on_hand - reserved | ✅ | — | — | — | — | ✅ | ✅ |
| Inventory | Compensating transactions | ✅ (adjustment) | — | ✅ | ✅ | — | ✅ | ✅ |
| Stock Txn | post_stock_transaction atomic | ✅ | — | — | — | — | ✅ | ✅ |
| Requisition | Create requisition | ✅ | ✅ | ✅ | ✅ (scope) | — | ✅ | ✅ |
| Requisition | Approve → reserve stock | ✅ | — | ✅ | ✅ | — | ✅ | ✅ |
| Requisition | Partial issue | ✅ | — | ✅ | ✅ | — | ✅ | ✅ |
| Transfer | Create transfer | ✅ | ✅ (same wh) | ✅ | ✅ | — | ✅ | ✅ |
| Transfer | Approve → dispatch → receive | ✅ | ✅ (same wh) | ✅ | ✅ | — | ✅ | ✅ |
| Audit | Create audit | ✅ | — | ✅ | ✅ (scope) | — | ✅ | ✅ |
| Audit | Approve → adjustment | ✅ | — | ✅ | ✅ | — | ✅ | ✅ |
| Hardware | Device registration | ✅ | — | ✅ | ✅ | — | — | ✅ |
| Hardware | Event ingestion | ✅ | ✅ (bad data) | ✅ | ✅ | ✅ (dup) | — | ✅ |
| Hardware | Last detected location | ✅ | — | — | — | — | — | ✅ |
| Hardware | Official vs detected | ✅ | — | — | — | — | — | ✅ |
| Hardware | Mismatch detection | ✅ | — | — | — | — | — | ✅ |
| Hardware | No vendor lock-in | ✅ | — | — | — | — | — | ✅ |
| Hardware | Works without hardware | ✅ | — | — | — | — | — | ✅ |
| Dashboard | KPIs present | ✅ | — | ✅ | ✅ | — | — | ✅ |
| Dashboard | Warehouse scope | ✅ | — | — | ✅ | — | — | ✅ |
| Dashboard | Date filters | ✅ | — | — | — | — | — | ✅ |
| Reporting | CSV export | ✅ | — | ✅ | ✅ | — | — | ✅ |
| Reporting | XLSX export | ✅ | — | ✅ | ✅ | — | — | ✅ |
| Reporting | Column selection | ✅ | — | — | — | — | — | ✅ |
| Reporting | Warehouse filter | ✅ | — | — | ✅ | — | — | ✅ |
| Reporting | Monthly snapshot | ✅ | ✅ (immutable) | ✅ | ✅ | — | — | ✅ |
| Reporting | Report execution audited | ✅ | — | — | — | — | — | ✅ |
| Integration | System CRUD | ✅ | — | ✅ | — | ✅ (cred update) | — | ✅ |
| Integration | Credential encryption | ✅ | — | — | — | ✅ | — | ✅ |
| Integration | External mappings | ✅ | — | ✅ | ✅ (org) | — | — | ✅ |
| Import | CSV import | ✅ | ✅ (mixed) | ✅ | ✅ (org) | ✅ (idempotent) | — | ✅ |
| Search | Query search | ✅ | — | ✅ | ✅ | — | — | ✅ |
| Search | Empty query | ✅ | — | — | — | — | — | ✅ |
| Search | Org scope | ✅ | — | — | ✅ | — | — | ✅ |
| AI | Demand forecast | ✅ | ✅ | ✅ | ✅ | — | — | ✅ |
| AI | Reorder recommendation | ✅ | — | ✅ | ✅ | — | — | ✅ |
| AI | Slow stock detection | ✅ | — | ✅ | ✅ | — | — | ✅ |
| AI | Anomaly detection | ✅ | — | ✅ | ✅ | — | — | ✅ |
| AI | NL search | ✅ | — | ✅ | — | — | — | ✅ |
| AI | Summary | ✅ | — | ✅ | ✅ | — | — | ✅ |
| AI | Read-only (no mutation) | ✅ | — | — | — | — | — | ✅ |
| AI | Output labeled analytical | ✅ | — | — | — | — | — | ✅ |
| Gate Pass | Creation | ✅ | — | ✅ | ✅ | — | — | ✅ |
| Gate Pass | Approval workflow | ✅ | ✅ (wrong status) | ✅ | ✅ | — | — | ✅ |
| Gate Pass | Audit trail | ✅ | — | — | — | — | — | ✅ |
| Gate Pass | Cross-org blocked | ✅ | — | — | ✅ | — | — | ✅ |
| Warehouse Task | Task creation | ✅ | — | ✅ | ✅ | — | — | ✅ |
| Warehouse Task | Picking list | ✅ | ✅ (unverified) | ✅ | ✅ (org) | — | — | ✅ |
| Warehouse Task | Packing list | ✅ | — | ✅ | ✅ | — | — | ✅ |
| Warehouse Task | Cycle count | ✅ | — | ✅ | ✅ (scope) | — | ✅ | ✅ |
| Warehouse Task | Putaway recs | ✅ | ✅ | ✅ | — | — | — | ✅ |

**Legend:** ✅ = Full coverage, 🚧 = Partial/Planned, ❌ = Gap identified

---

## 3. Risk Assessment

### 3.1 Critical Risks (P0)

| # | Risk | Impact | Likelihood | Mitigation | Status |
|---|---|---|---|---|---|
| 1 | `Organization.objects.first()` in `org_for()` fallback | Cross-tenant data leakage | Medium | Use `org_for()` consistently in all views | **Open** — See `services.py:33` |
| 2 | `idempotency_key` has no unique constraint test | Duplicate stock postings | Medium | Add idempotency test | **Open** |
| 3 | `DEBUG=True` in dev `.env` | Information disclosure (stack traces) | High | Ensure `DEBUG=False` in prod | **Open** — Documented |
| 4 | `DJANGO_SECRET_KEY=replace-me-with-a-long-random-secret` | Session forgery | High | Rotate in production | **Open** — Documented |
| 5 | No CSP header | XSS via injection | Medium | Add CSP middleware | **Open** |
| 6 | `ALLOWED_HOSTS` not configured for prod | Host header attacks | Medium | Configure in prod settings | **Open** |

### 3.2 High Risks (P1)

| # | Risk | Impact | Likelihood | Mitigation | Status |
|---|---|---|---|---|---|
| 7 | No idempotency on other write endpoints | Duplicate data | Low | Add idempotency to all writes | **Open** |
| 8 | No rate limiting on auth endpoints (login) | Brute force | Medium | Add django-axes or similar | **Open** |
| 9 | No HSTS header | SSL stripping | Medium | Add HSTS in prod | **Open** |
| 10 | No X-Frame-Options header | Clickjacking | Medium | Add security headers | **Open** |
| 11 | Frontend `.jsx` not `.tsx` despite TS in deps | Type safety | Low | Migrate to TypeScript | **Open** |
| 12 | No input sanitization on `notification_content` | XSS | Low | Sanitize or use safe rendering | **Open** |

### 3.3 Medium Risks (P2)

| # | Risk | Impact | Likelihood | Mitigation | Status |
|---|---|---|---|---|---|
| 13 | Naive datetime warnings in tests | Date filtering issues | Low | Use `timezone.now()` consistently | **Open** |
| 14 | File uploads not scanned for malware | Malware upload | Low | Add AV scanning in prod | **Open** |
| 15 | No API versioning beyond path | Breaking changes | Low | Use versioned URLs | **Open** |
| 16 | No structured logging | Debugging difficulty | Low | Add structured logging | **Open** |

---

## 4. Test Environment Configuration

### 4.1 Local Development
- **Docker Compose** with 6 services: db (PostgreSQL 16), redis (7), backend (Django 5.2.6), frontend (Vite dev), web (nginx), celery/worker/beat
- **Ports:** Frontend `5173`, API `8088` (via nginx), DB `5432`, Redis `6379`
- **Credentials:** `admin / Admin123!` (superuser), `incharge/approver/worker/manager / Demo123!`

### 4.2 Test Database
- Auto-created per test run as `test_smart_inventory`
- All migrations applied automatically
- Destroyed after test run

### 4.3 CI/CD Considerations
- `verify-compose.sh` runs `docker compose config`, `check`, `test`, and `smoke-check.sh`
- Tests should run with `--noinput` in CI
- Use `--keepdb` for faster iteration in CI after initial DB creation
