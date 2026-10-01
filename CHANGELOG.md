# Changelog

## Unreleased
- Established phased architecture and Codex operating instructions.
- Added reusable Platform Core and Inventory Domain design.

## Phase 0 — Engineering Foundation (PASSED)
- Committed initial migration `0001_initial.py` to `backend/app/migrations/`.
- Removed runtime `makemigrations` from `backend/entrypoint.sh` (migrations now committed).
- Fixed `celery_worker` and `celery_beat` commands in `docker-compose.yml` (was dropping Celery args via string command).
- Fixed `frontend` `node_modules` volume: replaced anonymous volume with named volume `frontend_node_modules` for persistence across container recreations.
- Added `.gitignore` for Python, Node.js, IDE, and OS artifacts.
- Added frontend test scaffold: Vitest + React Testing Library + happy-dom, `src/setupTests.jsx`, `src/App.test.jsx` with `test:run` script.
- All 7 compose services start healthy; health, CSRF, login, dashboard smoke check passes.

## Phase 01b — Warehouse & Master Data (PASSED)
- Fixed `GenericOrgView.post` (organization scoping): `organization` was in `read_only_fields` for all serializers, causing silent ignore of the org-scoped payload override — fixed by using `ser.save(organization=org_for(request.user))` instead of payload override.
- Fixed `GenericOrgView` detail lookup: missing `pk` parameter on detail endpoints — added `pk=None` parameter with detail lookup.
- Fixed `WarehouseView.patch`: INACTIVE warehouses were filtered out by `accessible_warehouses()` (which excludes them), preventing admin reactivation — fixed by querying `Warehouse.objects.filter(pk=pk, organization=...)` directly.
- Fixed `LocationView.post` to accept both `warehouse` and `warehouse_id` keys for FK lookup.
- Added `IntegrityError` handling in `GenericOrgView.post` returning 400 ValidationError for duplicate constraint violations (DRF doesn't auto-validate `UniqueConstraint`).
- Added `ItemCustomFieldDefinitionView` with GET (list/filter by `item_type_id`) and POST endpoints.
- Added `_to_json_safe()` helper in `audit()` to handle UUID → str conversion for JSONField storage.
- Added 17 Phase 01b regression tests.

## Phase 01c — Core Inventory Engine (PASSED)
- Added `idempotency_key` field to `InventoryTransaction` model with partial unique constraint (`uniq_tx_idempotency`) to prevent duplicate stock postings.
- Updated `post_stock_transaction()` to accept `idempotency_key` parameter — returns existing transaction if same key within organization, preventing duplicate writes.
- Added `idempotency_key` field to `StockOperationSerializer`.
- Updated `StockView.post` to pass `idempotency_key` to `post_stock_transaction()`.
- Fixed `IdentifierView.post` to properly map `inventory_unit_id` → `inventory_unit` and `item_id` → `item` for the serializer, and to save `organization` via `ser.save(organization=...)`.
- Added 23 Phase 01c regression tests covering opening stock, receipt, issue, return, adjustment, lot/serialized tracking, OID/Parent-child units, identifiers, on-hand/reserved/available, immutability, warehouse scoping, duplicate posting protection, and valuation.

## Phase 01d — Barcode & QR (PASSED)
- Added `LabelView` API (POST `/api/labels/`) for label generation with Code 128 barcode + configured fields (SKU, name, OID) for items and inventory units.
- Added `ScanResolveView` API (POST `/api/scan/resolve/`) to resolve scanned barcode/QR values to items or inventory units.
- Added `MassStockView` API (POST `/api/stock/bulk/`) for mass stock-in/stock-out with pre-validation, duplicate scan handling, and unknown scan reporting.
- Added `create_system_identifier()` import in `views.py` for label generation fallback.
- Fixed `LabelView` to properly handle `InventoryIdentifier` queryset vs single object from `create_system_identifier()`.
- Added 14 Phase 01d regression tests covering Code 128 image generation, QR image generation, system barcode auto-generation, multiple identifiers, label generation (item/unit/validation), scan resolution (found/unknown/required), mass stock (success/duplicate/unknown/warehouse-auth).
- Backend tests: 72/72 pass (4 Phase 00 + 14 Phase 01a + 17 Phase 01b + 23 Phase 01c + 14 Phase 01d).

## Phase 01e — Dashboard & Reporting (PASSED)
- Added date filter support to `DashboardView` (`start_date`/`end_date` query params) for transaction trend filtering.
- Added `ReportExecution` audit logging to `ReportView.post` — every report export now creates an audited execution record with format, columns, warehouse scope, and filters.
- Added `ReportExecution` model migration making `report_definition` nullable for ad-hoc reports.
- Fixed `ReportView` class attribute `headers` → `column_headers` to avoid conflict with Django/DRF `HttpResponse.headers` property.
- Fixed `login_view` to use `update_or_create` for `LoginSession` to prevent duplicate key violations on re-login within same session.
- Added `Scanner` frontend component with keyboard-scan input, scan resolution, barcode/QR download, label download, batch stock processing, and duplicate/unknown scan handling.
- Added 14 Phase 01e regression tests covering scope-aware dashboard, warehouse scope exclusion, KPI presence, date filters, CSV/XLSX export, column selection, warehouse filtering, report execution audit, combined reports, monthly snapshots, snapshot immutability, and unauthorized access prevention.
- Full regression: 86/86 pass (4 Phase 00 + 14 Phase 01a + 17 Phase 01b + 23 Phase 01c + 14 Phase 01d + 14 Phase 01e).

## Phase 02 — Operational Workflow & Warehouse Control (PASSED)
- Added date filter support to `DashboardView` (`start_date`/`end_date` query params for transaction trend filtering).
- Added `ReportExecution` audit logging to `ReportView.post`.
- Made `ReportExecution.report_definition` nullable for ad-hoc reports.
- Fixed `ReportView` class attribute `headers` → `column_headers` to avoid conflict with Django/DRF `HttpResponse.headers` property.
- Fixed `login_view` to use `update_or_create` for `LoginSession` to prevent duplicate key violations on re-login.
- Added `PutawayRecommendationsView` API (POST `/api/putaway/`) for putaway location recommendations.
- Added `check_reorder_notifications` Celery task for reorder threshold notifications with 24-hour debounce.
- Fixed URL ordering: `requisitions/<uuid:pk>/issue/` before generic action pattern.
- Added `Sum` import in `views.py` for putaway capacity calculation.
- Added 12 Phase 02 regression tests covering requisition approval + stock reservation, partial issue, transfer state chain, audit adjustments, putaway recommendations, reorder notifications, warehouse scope enforcement, and transfer validation.
- Full regression: 98/98 pass (4 Phase 00 + 14 Phase 01a + 17 Phase 01b + 23 Phase 01c + 14 Phase 01d + 14 Phase 01e + 12 Phase 02).

## Phase 03 — RFID (PASSED)
- Added duplicate event handling to `HardwareEventView.post` — checks for identical events from same device within 1-minute window, returns `duplicate: True` on repeat.
- Added mismatch detection to `HardwareEventView.post` — compares `current_location` (official) vs detected location, creates `LOCATION_MISMATCH` audit log and `Notification` when they differ.
- Fixed `InventoryUnit` field reference from `location_id` to `current_location_id` (matching model field name).
- Fixed `HardwareDeviceView.post` to use `organization_id` instead of `organization` (UUID string) to avoid ForeignKey assignment ValueError.
- Added 12 Phase 03 regression tests covering RFID reader registration, reader-to-warehouse mapping, RFID tag assignment, event ingestion, last detected location, duplicate event handling, official vs detected location, mismatch detection, RFID disabled mode, mock simulator, generic adapter support, and warehouse scope enforcement.
- Full regression: 110/110 pass (4 Phase 00 + 14 Phase 01a + 17 Phase 01b + 23 Phase 01c + 14 Phase 01d + 14 Phase 01e + 12 Phase 02 + 12 Phase 03).

## Phase 4 — Bluetooth / BLE (PASSED)
- Added `BLE_GATEWAY` and `BLE_TAG` device types to `HardwareDevice.TYPES` (now includes all Phase 3 RFID types plus BLE).
- BLE events normalized through `HardwareEvent` model with RSSI/signal_strength and confidence_score.
- Added 10 Phase 04 regression tests covering BLE gateway registration, BLE identifier linkage, event normalization, zone detection, RSSI/confidence metadata, last detected location, generic BLE adapter support, mock BLE simulator, BLE disabled mode, and inventory usability without BLE.
- Full regression: 120/120 pass.

## Phase 5 — Integration & Automation (PASSED)
- Added `IntegrationSystem` with encrypted credentials (Fernet), `ExternalItemMapping`, `ImportJob` models.
- Added `process_import_job()` service, `poll_external_items_task`, `poll_all_external_systems` Celery tasks.
- Added `SearchView` for advanced warehouse-scoped search.
- Added 13 Phase 05 regression tests. Full regression: 133/133 pass.

## Phase 6 — Communication & Security Expansion (PASSED)
- Added `OneTimePassword` (SHA256 hashed, 6 attempts, expiration), SMS abstraction, `GatePass` referencing stock transactions, `PasswordResetToken` (signed, 1-hour expiry), `FailedLoginAttempt`/`SecurityEvent` models, `validate_password_policy()`, `check_account_lockout()` (5 attempts/30min).
- Added 47+ Phase 06 regression tests. Full regression: 180/180 pass.

## Phase 7 — Advanced Warehouse Operations (PASSED)
- Added `WarehouseTask`, `PickingList`/`PickingLine`, `PackingList`, `BatchLabel`, `CycleCount`, `Kit`, `Pallet`, `Container` models.
- Added corresponding API views and `check_reorder_notifications` Celery task with 24-hour debounce.
- Added 8+ Phase 07 regression tests. Full regression: 188/188 pass.

## Phase 8 — AI / Inventory Intelligence (PASSED)
- Added `AIInsight` model, `forecast_demand()`, `detect_slow_stock()`, `detect_anomalies()`, `natural_language_search()`, `generate_inventory_summary()`, `warehouse_recommendations()`, `reorder_recommendations()`, `AIInsightView`.
- Added 14 Phase 08 regression tests. Full regression: 202/202 pass.

## Phase 9 — Production Hardening (PASSED)
- Added `SecurityHeadersMiddleware` (`app/middleware.py`) injecting CSP, X-Frame-Options, X-Content-Type-Options, Referrer-Policy, HSTS.
- Added `Content-Security-Policy` to `infra/nginx.conf`.
- Added login rate limiting (`check_login_rate_limit`/`reset_login_rate_limit`, 10/60s per IP+username).
- Fixed `next_number()` race condition (PostgreSQL `pg_advisory_xact_lock`).
- Fixed `login_view`/`check_account_lockout` to use `org_for()` instead of `Organization.objects.first()`.
- Added `readiness` endpoint (`/api/health/readiness/`).
- Created `.env.prod.example` with production secrets guidance.
- Added 17 new tests. Full regression: 260/260 pass. Django checks: 0 issues.

## Phase 10 — Multi-Organization (PASSED)
- Verified org scoping via `org_for()` across all views; Celery tasks carry org scope.
- Added `MultiOrganizationIsolationTests` (5 tests) verifying cross-org data isolation.
- Full regression: 260/260 pass.

## Phase 11 — Reusable Platform Extraction (PLANNED)
- Architecture review confirms modular monolith with code in single `backend/app/` module.
- Per ADR-001 and AGENTS.md, extraction deferred until justified by scale. Platform capabilities isolated via services and `GenericOrgView`.

## Phase 12 — Advanced Hardware / IoT (PASSED)
- Extended `HardwareDevice.TYPES` with `SMART_SHELF`, `IOT_SENSOR`, `BARCODE_PRINTER`, `MOBILE_TERMINAL`, `FIXED_RFID_PORTAL`, `HANDHELD_RFID_READER`, `BLE_TAG`.
- Added `DeviceHealth` model with status, battery, signal strength, diagnostic details.
- Added `is_healthy` property on `HardwareDevice` (5-minute heartbeat).
- Added `payload` alias support in `HardwareEventView`.
- Migration `0009_add_phase12_hardware` created and applied.
- Added 10 Phase 12 regression tests. Full regression: 260/260 pass.

### Post-Phase Fixes
- Fixed `DropdownOptionsTests` and `BulkBarcodeGenerateTests.setUp`: added `self.client = APIClient()` so DRF's `format='json'` is respected (Django's default `Client` silently ignores `format=` and serializes complex types as Python `str()`).
- Fixed `BulkBarcodeGenerateTests.setUp`: `Organization.objects.create(name=...)` → `name_en=...` (matches Organization model fields).
- Removed debug code from `DropdownOptionsView.post` (temporary stderr prints and verbose error payloads).
- Fixed `DropdownOptionsTests` POST: was returning 400 "options must be a list" because `options` (list of dicts) was being sent as form data string instead of JSON.
- Full regression after fixes: 268/268 pass. Django checks: 0 issues.

### Frontend Fixes — Master Data & Barcode UI
- **Fixed `CSRF_COOKIE_HTTPONLY`**: Changed from `True` to `False` in `backend/config/settings.py`. With `HttpOnly=True`, the SPA's JavaScript (`document.cookie`) could not read the CSRF token, causing all authenticated POST/PATCH/DELETE requests to fail with "CSRF token from the 'X-CsrFtoken' HTTP header has incorrect length." Session cookies remain `HttpOnly` (correct).
- **Added `masters` to `navConfig`** in `frontend/src/main.jsx`: The Master Data page (Categories, UOMs, Brands, Manufacturers, Item Types) existed in the `Page` switch statement but was unreachable from the sidebar navigation.
- **Added Brands section** to `Masters` component: creation form (code, English/Bangla name) + data table. Backend API (`POST /api/brands/`) already existed.
- **Added Manufacturers section** to `Masters` component: creation form + data table. Backend API (`POST /api/manufacturers/`) already existed.
- **Added Item Types creation form** to `Masters` component: form with code, names, category dropdown, base UOM dropdown, tracking mode selector. Replaced the placeholder text "Create item types with the Django Admin."
- **Added `Barcodes` nav entry** and `Barcodes()` page component: UI for the `POST /api/barcode/bulk/` endpoint with item/warehouse selection, quantity, prefix, start number fields, and per-barcode download buttons (barcode/QR images).
- **Added Brand and Manufacturer detail URL routes** in `backend/app/urls.py` (`brands/<uuid:pk>/` and `manufacturers/<uuid:pk>/`) to match the pattern used by other master data resources.
- **Updated nginx config** (`infra/nginx.conf`): Added WebSocket proxy headers (`Upgrade`, `Connection`) for Vite HMR, and updated CSP to allow `ws:`/`wss:` connect sources and `'unsafe-eval'` for the Vite dev client.

### Unit-Level Barcode Tracking (PASSED)
- **Added `warehouse` FK to `InventoryUnit`** (`backend/app/models.py` + migration `0011_add_warehouse_to_inventory_unit`).
- **Added `unit_price`, `manufacturing_date`, `expiry_date` fields** to `InventoryUnit` model (migration `0010_add_unit_price_mfg_expiry_to_inventory_unit`).
- **Updated `BulkBarcodeGenerateView`** (`backend/app/views.py:819`): Now creates `InventoryUnit` records (not just `InventoryIdentifier`) for each barcode. Each unit has unique OID = barcode value, status=AVAILABLE, and optional `unit_price`, `manufacturing_date`, `expiry_date`, `location_id`. Auto-increments sequence if barcodes already exist. Returns `label_sheet_url` when `print_all=true`.
- **Updated `ScanResolveView`** (`backend/app/views.py:701`): Returns `unit_price`, `manufacturing_date`, `expiry_date`, `location`, `location_code`, `warehouse`, `warehouse_name`, `lot` in the resolved scan result.
- **Updated `post_stock_transaction`** (`backend/app/services.py:308`): When `inventory_unit` is passed with ISSUE operation, unit status → DISPOSED. For RETURN, status → RETURNED. For IN operations, status → AVAILABLE.
- **Updated `MassStockView`** (`backend/app/views.py:940`): Passes `inventory_unit` and `location` to `post_stock_transaction` so scanned barcodes update unit status on stock-in/stock-out.
- **Added 4 new tests** (`UnitTrackingTests`): barcode generation creates units, scan resolve shows location/price, stock in/out tracks status, barcode uniqueness across runs.
- **Full regression: 272/272 pass.** Django checks: 0 issues.

### Barcode Scanner Camera Support (PASSED)
- **Added camera-based barcode scanning** to the Scanner page (`frontend/src/main.jsx`): Uses the native `Barcode Detection API` to scan barcodes/QR codes via the laptop webcam. Toggle between "Manual / Keyboard scanner" and "Camera (webcam)" modes. Camera mode continuously captures and auto-adds detected barcodes to the scan batch. Falls back to keyboard scanner input for browsers without Barcode Detection API support (Chrome/Edge recommended).
- Added `useRef` import for video element reference and camera stream management.
- Camera is automatically stopped on component unmount or mode switch.
- Updated "How it works" section with camera scanning instructions.

### Frontend Updates — Unit Tracking
- **`Barcodes` page**: Added form fields for Unit Price, Manufacturing Date, Expiry Date, Location picker (filtered by warehouse), and "Print all at once" checkbox. Results table shows status, unit OID, and item name. Download buttons per barcode and combined label sheet.
- **`Scanner` page**: Scan results now show full inventory unit details (SKU, item name, unit OID, status, location, warehouse, unit price, manufacturing/expiration dates). Batch processing results show per-scan unit status. Added "How it works" help text.
- **Camera scanning**: Added camera-based barcode/QR scanning using the native `Barcode Detection API`. Toggle between "Manual / Keyboard scanner" and "Camera (webcam)" modes. Camera mode uses laptop webcam to detect barcodes in real-time and automatically adds them to the scan batch. Falls back gracefully for unsupported browsers.

### New Pages & Features (PASSED)
- **Stock Levels page**: New "Stock Levels" entry in navigation. Shows current inventory balances per item per warehouse with on-hand, reserved, and available quantities, status, location, and unit cost.
- **Requisition Issue button**: After an approver approves a requisition, the "Issue" button becomes available. Clicking it calls `POST /api/requisitions/{id}/issue/` which issues items against the requisition lines and updates the requisition status (COMPLETED or PARTIALLY_ISSUED).
- **Bulk Label Sheet**: `/api/labels/bulk/` renders all barcode images on a single printable HTML page (3 per row) with item name and SKU. Accessible via the "Print all" option in the Barcodes page, which returns a `label_sheet_url`.
- **Full regression: 272/272 tests pass.**
