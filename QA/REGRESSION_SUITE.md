# Regression Suite

This document tracks all fixes applied during the QA phase and the regression tests that should prevent recurrence.

## Fixes Applied

### REG-001: GenericOrgView.post() pk handling (FIXED)
- **Bug**: POST to detail URLs (e.g., /api/brands/{id}/) caused `TypeError: got an unexpected keyword argument 'pk'`
- **Fix**: Changed signature from `def post(self, request)` to `def post(self, request, pk=None)` with update logic
- **Files**: `backend/app/views.py:278`
- **Regression Test**: Login as admin, edit a brand/category/UOM, verify 200 response

### REG-002: ReorderView UUID validation (FIXED)
- **Bug**: Empty `warehouse_id` caused `ValueError: badly formed hexadecimal UUID string`
- **Fix**: Added validation check before querying UUID fields
- **Files**: `backend/app/views.py:1589`
- **Regression Test**: Submit reorder form without warehouse, verify 400 response

### REG-003: RequisitionActionView transaction scope (FIXED)
- **Bug**: APPROVE action failed with `TransactionManagementError: select_for_update cannot be used outside of a transaction`
- **Fix**: Added `@transaction.atomic` decorator
- **Files**: `backend/app/views.py:1421`
- **Regression Test**: Approve a requisition, verify success and stock reservation

### REG-004: Masters edit (FIX -> PATCH) (FIXED)
- **Bug**: Edit operations used POST to detail URLs which triggered GenericOrgView.post() error
- **Fix**: Added `edit()` function using PATCH method, replaced all edit button calls
- **Files**: `frontend/src/main.jsx:287-288`
- **Regression Test**: Edit a category, verify updated via PATCH

### REG-005: Inventory component validation (FIXED)
- **Bug**: Submitting stock form without warehouse/item caused 400 validation error
- **Fix**: Added required field validation before API call
- **Files**: `frontend/src/main.jsx:299`
- **Regression Test**: Submit stock form without warehouse, verify alert message

### REG-006: Reorder component validation (FIXED)
- **Bug**: Submitting reorder without warehouse caused ValueError
- **Fix**: Added required field validation before API call
- **Files**: `frontend/src/main.jsx:307`
- **Regression Test**: Submit reorder without warehouse, verify alert message

### REG-007: Chart.js dependency (FIXED)
- **Bug**: `npm ci` failed, chart.js not installed
- **Fix**: Ran `npm install` to install missing dependencies
- **Files**: `frontend/package.json`, `frontend/package-lock.json`
- **Regression Test**: `npm run build` succeeds

### REG-008: Stock Level filter (FIXED)
- **Bug**: Filter compared warehouse code (string) against UUID
- **Fix**: Added `warehouse_id` field to backend response, fixed frontend filter
- **Files**: `backend/app/views.py:965`, `frontend/src/main.jsx:580-582`
- **Regression Test**: Select warehouse filter, verify filtered results

### REG-009: Stock Level filter on select change (FIXED)
- **Bug**: Filter only applied on Refresh button click, not when selecting a warehouse
- **Fix**: Added `balances.reload()` call in select onChange handler
- **Files**: `frontend/src/main.jsx:582`
- **Regression Test**: Change warehouse select, verify data reloads with filter

### REG-010: Reports NaN display (FIXED)
- **Bug**: Numeric columns in Reports DataTable showed "NaN"
- **Fix**: Changed render function from `r=>Number(r||0)` to `row=>Number(row[c]||0)`
- **Files**: `frontend/src/main.jsx:309`
- **Regression Test**: Load Reports page, verify numeric columns show integers

### REG-011: Reports integer values (FIXED)
- **Bug**: Backend returned decimal strings (e.g., "10.000000")
- **Fix**: Changed `str(b.quantity)` to `str(int(b.quantity))` in _inventory_report_data()
- **Files**: `backend/app/views.py:1794`
- **Regression Test**: Export CSV report, verify integer values

### REG-012: Login history public IP (FIXED)
- **Bug**: Login history showed private Docker IPs (172.x.x.x) instead of public IPs
- **Fix**: Added `resolve_public_ip()` and `geolocate_ip()` in services.py
- **Files**: `backend/app/services.py:102-143`, `backend/app/views.py:87-112`
- **Regression Test**: Login and check login history shows public IP with geolocation

### REG-013: Login history Region column (FIXED)
- **Bug**: Region field was stored but not returned/displayed
- **Fix**: Added `region` and `location_source` to LoginHistoryView API response
- **Files**: `backend/app/views.py:1694`
- **Regression Test**: Login history shows Region column

### REG-014: Users edit buttons (FIXED)
- **Bug**: Users DataTable had no edit button, only delete
- **Fix**: Added edit (✎) button in DataGrid actions column
- **Files**: `frontend/src/main.jsx:265`
- **Regression Test**: Click edit button on Users page, verify form populates and saves

### REG-015: Roles edit buttons (FIXED)
- **Bug**: Roles DataTable had no edit button, only delete
- **Fix**: Added edit (✎) button, made button label dynamic (Create/Update)
- **Files**: `frontend/src/main.jsx:274-275`
- **Regression Test**: Click edit button on Roles page, verify form populates and saves

## Pre-existing Issues (Not Fixed)

### REG-016: Barcode/QR image returns PDF instead of PNG
- **Status**: Pre-existing test failure
- **Tests**: `test_code128_barcode_image`, `test_qr_code_image`
- **Expected**: `image/png`
- **Actual**: `application/pdf`
- **Note**: The BarcodeImageView and QRImageView generate PDFs, not PNG images

### REG-017: Chart.js dependency missing (FIXED)
- **Status**: Fixed
- **Note**: Dependencies were not installed in Docker container; fixed via `npm install`

## Security Issues (Not Fixed - Require Configuration Changes)

### REG-018: Hardcoded credentials in frontend (Not Fixed)
- **Status**: Open
- **Impact**: CRITICAL - admin/Admin123! credentials visible in source
- **Fix Required**: Remove from main.jsx, set to empty strings

### REG-019: SECRET_KEY default (Not Fixed)
- **Status**: Open
- **Impact**: HIGH - "dev-only-change-me" is insecure
- **Fix Required**: Set DJANGO_SECRET_KEY environment variable

### REG-020: DEBUG mode (Not Fixed)
- **Status**: Open
- **Impact**: HIGH - detailed error pages in development
- **Fix Required**: Set DJANGO_DEBUG=0 for production

## Regression Test Commands

```bash
# Run all backend tests
docker compose run --rm backend python manage.py test app.tests --noinput

# Run specific test classes
docker compose run --rm backend python manage.py test app.tests.InventoryCoreTests app.tests.BarcodeGenerationHistoryTests

# Build frontend
cd frontend && npm run build

# Check for regressions in security-critical areas
# (Add specific test commands here as tests are added)
```
