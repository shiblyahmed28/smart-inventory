# Architecture Analysis — Smart Inventory Platform

## Technology Stack

### Backend
- **Language**: Python 3.12
- **Framework**: Django 5.2 + Django REST Framework 3.18
- **Database**: PostgreSQL 16
- **Cache/Queue**: Redis 7
- **Background Jobs**: Celery 5.6
- **WSGI Server**: Gunicorn 23.0
- **Barcode Generation**: python-barcode 0.16.1
- **QR Generation**: qrcode[pil] 8.2
- **Excel**: openpyxl 3.1.5
- **PDF**: reportlab 4.4.3
- **Encryption**: cryptography 44.0.1
- **Authentication**: Django session-based authentication with CSRF tokens

### Frontend
- **Language**: JavaScript (JSX)
- **Framework**: React (latest)
- **Build Tool**: Vite 8.3.1
- **Charting**: chart.js 4.4.0 + react-chartjs-2 5.2.0
- **Barcode Scanner**: html5-qrcode

### Infrastructure
- **Containerization**: Docker + Docker Compose
- **Reverse Proxy**: Nginx 1.27-alpine
- **Deployment**: Docker Compose on desktop/VM

## Application Architecture

### Architecture Pattern
- **Modular monolith** (per ADR-001)
- Platform Core + Business Domains (per ADR-002)
- Organization-ready from day one (per ADR-003)
- Inventory ledger is authoritative (per ADR-004)

### Components
1. **Platform Core**: Users, RBAC, Sessions, Audit, Notifications, Settings, Localization
2. **Inventory Domain**: Items, Categories, Brands, UOMs, InventoryBalance, InventoryTransaction, InventoryUnit
3. **Workflow Domain**: Requisitions, Transfers, Audits, Picking/Packing, Gate Passes
4. **Hardware Adapters**: Barcode/QR/RFID/BLE device integration
5. **Reporting**: Dashboard, Inventory Reports, Monthly Snapshots
6. **Integration**: External system mappings, Import jobs, Webhooks

### Services
- `services.py`: Business logic including inventory transactions, reservations, geolocation, rate limiting, encryption

## Database
- **PostgreSQL** with UUID primary keys (except User which uses integer PK)
- **Key tables**:
  - `app_organization`, `app_userprofile`, `app_organizationmembership`
  - `app_role`, `app_rolepermission`, `app_rolewarehousecope`, `app_userroleassignment`
  - `app_warehouse`, `app_location`, `app_category`, `app_brand`, `app_uom`
  - `app_item`, `app_itemtype`, `app_inventorybalance`, `app_inventorytransaction`
  - `app_inventoryunit`, `app_inventoryidentifier`
  - `app_requisition`, `app_requisitionline`, `app_transfer`
  - `app_loginsession`, `app_auditlog`, `app_securityevent`
  - `app_barcodegenerationrecord`, `app_importjob`, `app_emailconfiguration`

## APIs
- **REST API**: Single Django REST Framework API at `/api/`
- **Authentication**: Session-based with CSRF tokens
- **CSRF**: `X-CSRFToken` header required for POST/PATCH/DELETE
- **Public endpoints**: `/api/health/`, `/api/auth/login/`, `/api/auth/csrf/`, `/api/barcode/<id>/`, `/api/qr/<id>/`

## Authentication Mechanism
- Session-based authentication using Django's built-in auth
- CSRF protection via `CsrfViewMiddleware`
- Login rate limiting (10 attempts per 60 seconds) with Redis cache
- Account lockout after repeated failures
- Password policy enforcement (min 8 chars, uppercase, lowercase, digit, special char)

## Authorization Model
- **Roles**: System-defined and custom roles assignable to users
- **Permissions**: Fine-grained permissions (e.g., USER_VIEW, ITEM_CREATE, STOCK_IN, REQUISITION_APPROVE)
- **Warehouse Scopes**: Roles can be scoped to specific warehouses
- **Organization Isolation**: All tenant-owned records carry organization scope
- **Two dimensions**: Role permissions (what) + warehouse scope (where)

## User Roles
- SUPER_ADMIN: Full access across all organizations
- ADMIN: Administrative access
- STORE_IN_CHARGE: Warehouse management
- STORE_APPROVER: Approval workflows
- STORE_WORKER: Operational tasks
- MANAGER: Management view

## Data Flows
1. React frontend makes REST requests to Django backend
2. Django authenticates via session cookie + CSRF token
3. Django evaluates permissions and organization/warehouse scope
4. Domain services validate and execute business operations
5. Database transactions apply changes atomically
6. Audit events recorded for all state changes
7. Background tasks queued via Celery for non-blocking operations
8. Read models updated to reflect committed state

## External Integrations
- **Email**: SMTP configuration (email credentials encrypted with Fernet)
- **SMS**: Twilio integration
- **Hardware**: Generic event-based adapter pattern
- **External Systems**: ExternalItemMapping for integration mappings

## Attack Surfaces
1. Authentication (login brute force, session hijacking)
2. Authorization (missing permission checks, IDOR, BOLA)
3. Input validation (SQL injection, XSS, path traversal)
4. File handling (barcode/QR image generation)
5. File uploads (import jobs)
6. Settings (sensitive configuration exposure)
7. Audit/security events access control
8. Multi-tenancy isolation
9. CSRF protection
10. Security headers

## Critical Business Functions
1. Inventory stock posting (RECEIPT, ISSUE, OPENING, RETURN, ADJUSTMENT)
2. Requisition creation and approval workflow
3. Transfer between warehouses
4. Physical stock audit
5. Reorder level management
6. Barcode/QR generation and tracking

## High-Risk Components
1. **StockView.post()** — No organization filter on warehouse query (line 633)
2. **BarcodeImageView/QRImageView** — Publicly accessible (AllowAny)
3. **SecurityEventView** — No permission check beyond authentication
4. **SensitiveSettingView** — No permission check beyond authentication
5. **Login form** — Hardcoded default credentials in frontend
6. **SECRET_KEY** — Insecure default "dev-only-change-me"
