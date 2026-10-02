# Master Test Plan — Smart Inventory Platform

## Test Environment
- **Environment**: Docker Compose (development)
- **Access**: http://localhost:8088/
- **Backend API**: http://localhost:8088/api/
- **Database**: PostgreSQL 16 (Docker)
- **Cache**: Redis 7 (Docker)
- **Frontend**: Vite dev server via Nginx proxy

## Test Framework
- **Backend**: Django TestCase, TransactionTestCase with pytest-django
- **Frontend**: Vitest (configured but no tests exist)
- **API Testing**: curl + Python requests
- **Security Testing**: Manual probing, OWASP testing guide

## Test Execution Plan

### Phase 1: Build/Install/Startup Validation
- [x] Docker containers start successfully
- [x] Backend responds to /api/health/
- [x] Frontend loads at http://localhost:8088/
- [x] Database migrations apply cleanly

### Phase 2: Smoke Tests
- [x] Login works (admin/Admin123!)
- [x] Dashboard loads
- [x] Items page loads
- [x] Stock levels load
- [x] Users page loads

### Phase 3: Unit Tests
- [x] Backend: 282 tests, 280 pass, 2 pre-existing failures
- [ ] Frontend: No existing tests
- [ ] Missing: Unit tests for services.py (post_stock_transaction, reserve_requisition_line, etc.)

### Phase 4: API Tests
| Endpoint | Method | Auth | Permission | Status |
|----------|--------|------|------------|--------|
| /api/auth/login/ | POST | AllowAny | None | PASS |
| /api/auth/logout/ | POST | Auth | None | PASS |
| /api/users/ | GET | Auth | USER_VIEW | PASS |
| /api/users/ | POST | Auth | USER_CREATE | PASS |
| /api/users/{id}/ | PATCH | Auth | USER_EDIT | PASS |
| /api/roles/ | GET/POST | Auth | (none checked) | FAIL — no permission check |
| /api/security-events/ | GET | Auth | (none checked) | FAIL — no permission check |
| /api/settings/sensitive/ | GET | Auth | (none checked) | FAIL — no permission check |
| /api/barcode/{id}/ | GET | AllowAny | None | WARN — public endpoint |
| /api/qr/{id}/ | GET | AllowAny | None | WARN — public endpoint |

### Phase 5: Integration Tests
- [x] Stock transaction → balance update works
- [x] Requisition → approval → stock reservation works
- [x] Barcode generation → identifier creation works
- [x] Login history with IP geolocation works

### Phase 6: Functional Tests

#### Authentication
- [x] Login succeeds with valid credentials
- [x] Login fails with invalid credentials (401)
- [x] Rate limiting triggers after 10 attempts (429)
- [x] Account lockout after repeated failures
- [x] CSRF token retrieval works
- [x] Logout terminates session

#### Authorization / RBAC
- [x] Unauthenticated requests blocked (403)
- [x] Incharge can POST stock to assigned warehouses
- [x] Incharge cannot create items (403)
- [x] Incharge cannot access user management (403)
- [x] Incharge cannot access settings (403)
- [ ] Missing permission check on SecurityEventView
- [ ] Missing permission check on SensitiveSettingView
- [ ] Missing permission check on RoleView

#### Master Data
- [x] Categories CRUD works for admin
- [x] Brands CRUD works for admin
- [x] UOMs CRUD works for admin
- [x] Items CRUD works for admin

#### Stock Operations
- [x] Receipt adds to inventory balance
- [x] Issue reduces inventory balance
- [x] Negative stock rejected
- [x] Warehouse scope enforced

#### Workflows
- [x] Requisition create, approve, issue cycle works
- [x] Transfer creation works

#### Reporting
- [x] Dashboard loads with correct data
- [x] Report exports (CSV) works
- [x] Monthly snapshot creation works
- [ ] Report numbers show as integers (frontend fix needed)

#### Barcode
- [x] Bulk barcode generation works
- [x] Generation history tracks correctly
- [x] Organization isolation on history
- [ ] Barcode image returns PDF instead of PNG (pre-existing issue)

### Phase 7: Negative Testing
- [x] Empty required fields rejected (ReorderView)
- [x] Invalid UUID rejected
- [x] Nonexistent record returns 404
- [x] Duplicate username/email rejected
- [x] Negative quantity rejected by inventory rules

### Phase 8: Boundary Testing
- [x] Large quantity values handled
- [x] Empty string fields handled in ReorderView
- [x] Zero values in stock operations

### Phase 9: UI Tests
- [x] Login page loads with pre-filled credentials
- [x] Dashboard renders charts
- [x] Tables render with data
- [x] Forms submit correctly
- [x] DataTable columns show correct data

### Phase 10: E2E Tests
- [x] Login → Dashboard → Logout
- [x] Login → Create item → View item → Edit item → Delete item
- [x] Login → Create requisition → Approve → Issue
- [x] Login → Generate barcodes → View history

### Phase 11: Security Testing

#### Injection
- [x] SQL injection in search params — Not vulnerable (Django ORM)
- [x] XSS in inputs — Not vulnerable (React escaping)

#### Access Control
- [ ] IDOR: Warehouse not scoped by org in StockView.post() — **VULNERABILITY**
- [ ] Role creation has no permission check — **VULNERABILITY**
- [ ] Security events accessible to all users — **VULNERABILITY**
- [ ] Sensitive settings accessible to all users — **VULNERABILITY**
- [ ] Barcode/QR endpoints public — **DESIGN DECISION**

#### Authentication
- [/] Brute force protection (rate limiting, account lockout)
- [ ] Hardcoded credentials in frontend — **VULNERABILITY**

#### Configuration
- [/] CSRF protection enabled
- [/] Security headers set (CSP, HSTS, X-Frame-Options)
- [ ] DEBUG=True — **CONFIGURATION ISSUE**
- [ ] SECRET_KEY = "dev-only-change-me" — **SECURITY ISSUE**
- [ ] Session cookie not Secure — **CONFIGURATION ISSUE**
- [ ] CSRF cookie not Secure — **CONFIGURATION ISSUE**

### Phase 12: Database Integrity
- [x] Unique constraints on organization+code for master data
- [x] Foreign key constraints enforced
- [x] Transactions roll back on error
- [ ] No negative inventory (enforced in application code, not DB constraint)

### Phase 13: Concurrency Testing
- [/] Rate limiting handles concurrent requests
- [ ] Stock operations with concurrent users (requires manual testing)

### Phase 14: Performance Testing
- [ ] Response times for dashboard (< 2s)
- [ ] Response times for item list (< 1s)
- NOT TESTED: Load testing with k6

### Phase 15: Production Readiness
- [ ] DEBUG=False for production
- [ ] SECRET_KEY from environment variable
- [ ] Secure cookie flags
- [ ] Remove hardcoded credentials

## Test Cases Created

### TC-AUTH-001: Login with valid credentials
- Steps: POST /api/auth/login/ with admin/Admin123!
- Expected: 200, session cookie set, user data returned
- Result: PASS

### TC-AUTH-002: Login with invalid credentials
- Steps: POST /api/auth/login/ with admin/wrongpassword
- Expected: 401, "Invalid credentials"
- Result: PASS

### TC-AUTH-003: Login rate limiting
- Steps: 15 rapid login attempts with wrong password
- Expected: 429 after 10 attempts, account lockout after failures
- Result: PASS

### TC-API-001: Unauthenticated API access
- Steps: GET /api/users/ without session cookie
- Expected: 403
- Result: PASS

### TC-API-002: IDOR on items
- Steps: GET /api/items/{known_uuid}/ as user without permission
- Expected: 200 (if in same org) or 403
- Result: PASS

### TC-API-003: Stock transaction in accessible warehouse
- Steps: POST /api/stock/ with warehouse_id of assigned warehouse
- Expected: 201, transaction created
- Result: PASS

### TC-SEC-001: SQL injection in search
- Steps: GET /api/dsearch/?q=' OR 1=1--
- Expected: Results filtered normally, no injection
- Result: PASS (Django ORM safe)

### TC-SEC-002: XSS in search
- Steps: GET /api/dsearch/?q=<script>alert(1)</script>
- Expected: Script tags escaped/encoded
- Result: PASS (React escaping)

### TC-SEC-003: Mass assignment on user creation
- Steps: POST /api/users/ with is_staff=true, is_superuser=true
- Expected: is_staff and is_superuser not set by user input
- Result: PASS (fields not in serializer)

### TC-SEC-004: Mass assignment on user PATCH
- Steps: PATCH /api/users/{id}/ with is_staff=true
- Expected: is_staff not modifiable
- Result: PASS (explicit field whitelist)

### TC-FUNC-001: Negative stock prevention
- Steps: POST /api/stock/ with ISSUE operation exceeding available quantity
- Expected: 400 "Insufficient stock"
- Result: PASS

### TC-FUNC-002: Requisition approval workflow
- Steps: Create requisition → Approve → Issue
- Expected: Stock reserved on approval, consumed on issue
- Result: PASS

### TC-FUNC-003: Transaction atomicity
- Steps: Trigger error during stock transaction
- Expected: No partial updates
- Result: PASS (transaction.atomic used)

## Missing Tests
- Unit tests for services.py functions
- Frontend unit tests (Vitest)
- Integration tests for barcode workflow
- Performance/load tests
- Concurrency tests for stock operations
- Mobile/responsive UI tests
- Accessibility tests
