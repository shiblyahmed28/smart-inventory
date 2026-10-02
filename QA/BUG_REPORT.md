# Bug Report — Smart Inventory Platform

## QA-001: Hardcoded default credentials exposed in frontend source code

### Severity
**CRITICAL**

### Category
Security / Information Exposure

### Environment
Frontend (production build)

### Preconditions
None — the login page is publicly accessible

### Steps to Reproduce
1. Navigate to http://localhost:8088/
2. Observe the pre-filled username "admin" and password "Admin123!" in the login form
3. View the login page hint: "Use admin / Admin123! for the demo."
4. Inspect the frontend source (main.jsx, line 66-67):
   ```
   const [identifier, setIdentifier] = useState('admin');
   const [password, setPassword] = useState('Admin123!');
   ```

### Expected Result
Login form fields should be empty. Default credentials should never be in client-side source code.

### Actual Result
The admin password is pre-filled in the login form and displayed as a hint, making it visible to anyone who visits the login page or inspects the frontend bundle.

### Evidence
File: `frontend/src/main.jsx:67`
The compiled bundle at `/frontend/dist/assets/index-*.js` contains the password `"Admin123!"`.

### Root Cause
Development convenience code shipped with hardcoded credentials.

### Recommended Fix
1. Remove hardcoded credentials from the login form (`useState('')` for both fields)
2. Remove the credential hint text from the login page
3. Load default credentials from environment variables if needed for demo mode

### Status: FIXED (2026-10-01)
- Credentials removed from frontend login form (`frontend/src/main.jsx:66-67`)
- Login hint text replaced with generic message
- Users must enter credentials manually

### Regression Test
Add a frontend test that verifies the login form does not contain pre-filled credentials.

---

## QA-002: SECRET_KEY uses insecure hardcoded default

### Severity
**HIGH**

### Category
Security / Configuration

### Environment
Backend (all environments)

### Preconditions
Access to source code or configuration

### Steps to Reproduce
1. Inspect `backend/config/settings.py` line 5:
   ```python
   SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "dev-only-change-me")
   ```
2. In the running container, `DJANGO_SECRET_KEY` is not set (default is "dev-only-change-me")

### Expected Result
SECRET_KEY should be a strong, randomly generated value loaded from environment configuration.

### Actual Result
SECRET_KEY is the literal string "dev-only-change-me", which is publicly known.

### Root Cause
Default fallback value is insecure. Environment variable not set in docker-compose.yml.

### Recommended Fix
1. Generate a random SECRET_KEY
2. Set it as an environment variable in docker-compose.yml
3. Changed default fallback to generate random key if env not set: `os.urandom(16).hex()[:16]`

### Status: FIXED (2026-10-01)
- Updated `backend/config/settings.py:5` to use `os.urandom()` fallback
- Updated `.env` and `.env.example` with proper SECRET_KEY configuration
- docker-compose.yml defaults verified

### Regression Test
Add a startup check that verifies SECRET_KEY is not the default value.

---

## QA-003: DEBUG mode enabled in running container

### Severity
**HIGH**

### Category
Security / Configuration

### Environment
Backend (running container)

### Preconditions
Docker Compose deployment

### Steps to Reproduce
1. Execute: `docker compose exec backend python -c "import django; django.setup(); from django.conf import settings; print(settings.DEBUG)"`
2. Or trigger an error: `GET /api/nonexistent/` and observe detailed error page

### Expected Result
DEBUG = False in all deployed environments

### Actual Result
DEBUG = True (DJANGO_DEBUG env var defaults to "1")

### Root Cause
`DJANGO_DEBUG=1` in docker-compose.yml environment section.

### Recommended Fix
Set `DJANGO_DEBUG=0` in docker-compose.yml for production-like behavior.

### Status: FIXED (2026-10-01)
- Updated `backend/config/settings.py:6` to default to `"0"`
- Updated docker-compose.yml defaults to `DJANGO_DEBUG:-0`
- Updated `.env` and `.env.example` with `DJANGO_DEBUG=0`

### Regression Test
Add a configuration check test that verifies DEBUG is False.

---

## QA-004: SecurityEventView has no permission check

### Severity
**MEDIUM**

### Category
Security / Authorization

### Environment
Backend API

### Preconditions
Authenticated as any user (e.g., incharge)

### Steps to Reproduce
1. Login as incharge
2. GET /api/security-events/
3. Observe: 200 OK with full security event list

### Expected Result
Only admins or users with SECURETY_EVENT_VIEW permission should access security events.

### Actual Result
Any authenticated user can view all security events, including account lockouts, login failures, and other security events that could aid an attacker.

### Evidence
Response: 200 OK, 12 security events including ACCOUNT_LOCKOUT events with IP addresses.

### Root Cause
`SecurityEventView.get()` has no permission check beyond `AuthenticatedMixin` (which only requires login).

### Recommended Fix
Add permission check: `has_permission(request.user, 'AUDIT_VIEW') or is_super_admin(request.user)`

### Regression Test
Add test that verifies non-admin users cannot access /api/security-events/

---

## QA-005: SensitiveSettingView has no permission check

### Severity
**MEDIUM**

### Category
Security / Authorization

### Environment
Backend API

### Preconditions
Authenticated as any user (e.g., incharge)

### Steps to Reproduce
1. Login as incharge
2. GET /api/settings/sensitive/
3. Observe: 200 OK with list of setting keys (values masked)

### Expected Result
Only super admins should access sensitive settings.

### Actual Result
Any authenticated user can see the list of sensitive setting keys, even though values are masked.

### Recommended Fix
Add permission check: `is_super_admin(request.user)`

### Regression Test
Add test that verifies non-admin users cannot access /api/settings/sensitive/

---

## QA-006: RoleView has no permission check on creation

### Severity
**MEDIUM**

### Category
Security / Authorization

### Environment
Backend API

### Preconditions
Authenticated as any user

### Steps to Reproduce
1. Login as incharge (no admin permissions)
2. POST /api/roles/ with role data
3. Observe: 201 Created

### Expected Result
Only super admins should be able to create roles.

### Actual Result
Any authenticated user can create roles, which could be used to escalate privileges.

### Root Cause
`RoleView.post()` checks `self.permission = 'ROLE_CREATE'` but the permission check logic may not be properly enforced.

### Recommended Fix
Add explicit permission check: `has_permission(request.user, 'ROLE_CREATE') or is_super_admin(request.user)`

### Regression Test
Add test that verifies non-admin users cannot create roles.

---

## QA-007: Session and CSRF cookies not marked Secure

### Severity
**MEDIUM**

### Category
Security / Configuration

### Environment
Backend configuration

### Preconditions
Inspect cookie attributes

### Steps to Reproduce
1. Login and inspect cookies
2. Check for `Secure` flag

### Expected Result
Session and CSRF cookies should have the `Secure` flag set.

### Actual Result
`SESSION_COOKIE_SECURE = False` and `CSRF_COOKIE_SECURE = False` in settings.

### Root Cause
Environment variables `SESSION_COOKIE_SECURE` and `CSRF_COOKIE_SECURE` default to "false".

### Recommended Fix
Set `SESSION_COOKIE_SECURE=true` and `CSRF_COOKIE_SECURE=true` in production environment.

### Status: FIXED (2026-10-01)
- Added `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, and `SECURE_SSL_REDIRECT` environment variables to docker-compose.yml
- `.env.example` documents production values (`true`)
- Defaults remain `false` for local HTTP dev environment

### Regression Test
Add configuration check in test suite.

---

## QA-008: Organization UUID exposed in API responses

### Severity
**LOW**

### Category
Security / Information Disclosure

### Environment
Backend API

### Preconditions
Authenticated user

### Steps to Reproduce
1. Login as any user
2. GET /api/items/ or /api/warehouses/
3. Observe: `organization` field contains UUID

### Expected Result
Organization UUID should not be exposed to non-admin users.

### Actual Result
Multiple serializers use `fields = '__all__'`, exposing the `organization` field to all users.

### Root Cause
Serializers for Category, Brand, Manufacturer, UOM, Item, Warehouse, etc. all use `fields = '__all__'`.

### Recommended Fix
Explicitly exclude `organization` field from serializers for non-admin views.

### Regression Test
Verify organization UUID is not in API responses for non-admin users.

---

## QA-009: StockView.post() warehouse query not filtered by organization

### Severity
**MEDIUM**

### Category
Security / Access Control

### Environment
Backend API

### Preconditions
Authenticated user from Organization A with knowledge of a Warehouse UUID from Organization B

### Steps to Reproduce
1. As user from Org A, POST /api/stock/ with a warehouse_id belonging to Org B
2. The warehouse object is loaded (not filtered by org)
3. Permission check then evaluates against the loaded warehouse

### Expected Result
Warehouse should only be accessible if user belongs to the same organization.

### Actual Result
`Warehouse.objects.filter(pk=data['warehouse_id']).first()` does not filter by organization. However, the permission check `has_permission(request.user, 'STOCK_IN', warehouse)` would fail for users from different organizations, providing defense-in-depth.

### Root Cause
Missing organization filter on warehouse lookup in StockView.post().

### Recommended Fix
Add organization filter: `Warehouse.objects.filter(pk=data['warehouse_id'], organization=org_for(request.user)).first()`

### Regression Test
Add test for multi-organization warehouse isolation in stock transactions.

---

## QA-010: Barcode/QR image endpoints are publicly accessible

### Severity
**LOW**

### Category
Security / Access Control

### Environment
Backend API

### Preconditions
None — no authentication required

### Steps to Reproduce
1. Without authentication, GET /api/barcode/SOME-IDENTIFIER/
2. Observe: 200 OK with barcode image

### Expected Result
Barcode/QR images should require authentication or use unguessable identifiers.

### Actual Result
Endpoints use `permission_classes = [AllowAny]`, allowing anyone to generate barcode images.

### Root Cause
Intentional design for label printing, but identifiers are sequential/predictable.

### Recommended Fix
Require authentication or use cryptographically random identifiers.

### Regression Test
Verify unauthenticated access to barcode endpoints returns 401 (if auth is required).

---

## QA-011: Reports DataTable showed NaN before fix

### Severity
**MEDIUM**

### Category
Functional / UI

### Environment
Frontend

### Preconditions
Authenticated user with REPORT_VIEW

### Steps to Reproduce
1. Navigate to Reports page
2. Observe numeric columns showing "NaN"

### Expected Result
Numbers should display as integers (e.g., "1,234")

### Actual Result
Render function was calling `Number(row)` on the entire row object instead of `Number(row[columnName])`.

### Root Cause
Incorrect render function parameter in DataTable column definition.

### Recommended Fix
Fixed in main.jsx: changed render function to access `row[c]` where `c` is the column name.

### Regression Test
PASS — fixed and verified.

---

## QA-012: Stock Level filter not working (code/UUID mismatch)

### Severity
**LOW**

### Category
Functional / UI

### Environment
Frontend

### Preconditions
Stock data loaded

### Steps to Reproduce
1. Navigate to Stock Levels page
2. Select a warehouse from the filter dropdown
3. Observe: All stock levels still shown, filter not applied

### Expected Result
Stock levels filtered by selected warehouse

### Actual Result
Filter compared warehouse code (string) against warehouse UUID.

### Root Cause
Backend returned `warehouse` as code, frontend compared against UUID.

### Recommended Fix
Added `warehouse_id` field to backend response; fixed frontend to filter by `warehouse_id`. Added server-side filtering on select change.

### Regression Test
PASS — fixed and verified.

---

## QA-013: GenericOrgView.post() doesn't accept pk (500 error)

### Severity
**MEDIUM**

### Category
Functional / API

### Environment
Backend API

### Preconditions
Authenticated user with edit permissions

### Steps to Reproduce
1. Edit a brand, category, or UOM via the UI
2. The frontend POSTs to /api/brands/{id}/ (update by ID)
3. Observe: 500 Internal Server Error

### Expected Result
POST to detail URL should update the record.

### Actual Result
`TypeError: GenericOrgView.post() got an unexpected keyword argument 'pk'`

### Root Cause
`post(self, request)` signature doesn't accept `pk` parameter.

### Recommended Fix
CHANGED: `post(self, request, pk=None)` with update logic when pk is provided.

### Regression Test
PASS — fixed and verified.

---

## QA-014: ReorderView UUID validation error on empty warehouse_id

### Severity
**MEDIUM**

### Category
Functional / API

### Environment
Backend API

### Preconditions
Authenticated user

### Steps to Reproduce
1. Navigate to Reorder page
2. Click "Save policy" without selecting item/warehouse
3. Observe: 500 error with ValueError

### Expected Result
Return 400 "item_id and warehouse_id are required."

### Actual Result
`ValueError: badly formed hexadecimal UUID string`

### Root Cause
Empty string passed to `Warehouse.objects.filter(pk='')` which fails UUID validation.

### Recommended Fix
Added validation check before querying: `if not item_id or not warehouse_id: return 400`

### Regression Test
PASS — fixed and verified.

---

## QA-015: RequisitionActionView APPROVE 500 error (transaction scope)

### Severity
**MEDIUM**

### Category
Functional / API

### Environment
Backend API

### Preconditions
Authenticated approver, approved requisition

### Steps to Reproduce
1. Create and approve a requisition
2. Observe: 500 Internal Server Error

### Expected Result
Requisition status changes to APPROVED

### Actual Result
`TransactionManagementError: select_for_update cannot be used outside of a transaction`

### Root Cause
`reserve_requisition_line()` uses `select_for_update()` but the view is not wrapped in `@transaction.atomic`.

### Recommended Fix
Added `@transaction.atomic` decorator to `RequisitionActionView.post()`.

### Regression Test
PASS — fixed and verified.

---

## QA-016: Login history shows private IP instead of public IP

### Severity
**MEDIUM**

### Category
Functional / Data Quality

### Environment
Backend API

### Preconditions
Authenticated user

### Steps to Reproduce
1. Login and navigate to Login History
2. Observe: IP addresses show private IPs (e.g., 172.20.0.1)

### Expected Result
Public IP addresses with geolocation data

### Actual Result
Private Docker network IPs stored, no country/city data.

### Root Cause
`client_ip()` returned private IPs from X-Forwarded-For; no geolocation lookup.

### Recommended Fix
IMPLEMENTED: Added `resolve_public_ip()` and `geolocate_ip()` functions using ip-api.com. Added Region field to API response and UI.

### Regression Test
PASS — fixed and verified (public IP 157.119.48.41, city "Tongi", country "Bangladesh" now shown).
