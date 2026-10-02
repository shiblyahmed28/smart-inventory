# Feature Inventory — Smart Inventory Platform

## Authentication & Authorization

### Feature: User Login
- **Purpose**: Authenticate users and create session
- **Roles**: All users
- **UI**: Login page
- **API**: POST /api/auth/login/
- **Tables**: app_user, app_userprofile, app_loginsession, app_organizationsmembership
- **Expected**: CSRF token → login → session cookie → redirect
- **Validation**: Password policy, rate limiting (10/60s), account lockout
- **Security**: CSRF protection, session expiry, brute-force resistance
- **Tests**: test_login_username_and_email

### Feature: User Logout
- **Purpose**: Terminate session
- **Roles**: Authenticated users
- **API**: POST /api/auth/logout/
- **Tables**: app_loginsession
- **Expected**: Session terminated, LoginSession marked as LOGGED_OUT

### Feature: CSRF Token
- **Purpose**: Provide CSRF token for SPA forms
- **Roles**: All users
- **API**: GET /api/auth/csrf/

### Feature: Password Reset
- **Purpose**: Reset forgotten password via email
- **Roles**: All users
- **API**: POST /api/auth/password-reset/request/, POST /api/auth/password-reset/confirm/

### Feature: User Management
- **Purpose**: CRUD users, assign roles, deactivate users
- **Roles**: Super Admin, users with USER_VIEW/USER_CREATE/USER_EDIT
- **UI**: Users page (sidebar nav: users)
- **API**: GET/POST /api/users/, GET/PATCH/DELETE /api/users/{id}/, POST /api/users/{id}/force-logout/
- **Tables**: app_user, app_userprofile, app_organizationmembership
- **Validation**: Unique username/email, required fields
- **Security**: Field whitelisting (no mass assignment of is_staff/is_superuser), password hashing
- **Tests**: test_password_policy_violation

### Feature: Role Management
- **Purpose**: Create roles, assign permissions and warehouse scopes, deactivate
- **Roles**: Super Admin, users with ROLE_CREATE/ROLE_EDIT
- **UI**: Roles page (sidebar nav: roles)
- **API**: GET/POST /api/roles/, PATCH/DELETE /api/roles/{id}/
- **Tables**: app_role, app_rolepermission, app_rolewarehousescope
- **Validation**: Unique role code per org, permission assignment

### Feature: Role Assignment
- **Purpose**: Assign roles to users with optional warehouse scope
- **Roles**: Super Admin, users with USER_EDIT
- **API**: POST /api/role-assignments/
- **Tables**: app_userroleassignment

### Feature: Permissions
- **Purpose**: List available permissions
- **Roles**: Super Admin
- **API**: GET /api/permissions/

## Organization & Warehouse Management

### Feature: Warehouse Management
- **Purpose**: CRUD warehouses
- **Roles**: Super Admin, users with WAREHOUSE_CREATE/EDIT
- **UI**: Warehouses page
- **API**: GET/POST /api/warehouses/, GET/PATCH/DELETE /api/warehouses/{id}/
- **Tables**: app_warehouse

### Feature: Location Management
- **Purpose**: CRUD warehouse locations (hierarchical)
- **Roles**: Super Admin, users with SETTINGS_MANAGE
- **UI**: Locations page
- **API**: GET/POST /api/locations/, PATCH/DELETE /api/locations/{id}/

### Feature: Master Data
- **Purpose**: CRUD categories, brands, manufacturers, UOMs, item types, suppliers
- **Roles**: Super Admin, users with SETTINGS_MANAGE (categories/brands/uoms)
- **UI**: Master Data page (sidebar nav: masters)
- **API**: GET/POST /api/categories/, /api/brands/, /api/uoms/, /api/manufacturers/, /api/item-types/, /api/suppliers/ and detail variants
- **Tables**: app_category, app_brand, app_manufacturer, app_uom, app_uomconversion, app_itemtype, app_supplier

## Inventory Management

### Feature: Item Management
- **Purpose**: CRUD items/SKUs with category, type, brand, supplier
- **Roles**: Super Admin, users with ITEM_CREATE/EDIT
- **UI**: Items page (sidebar nav: items)
- **API**: GET/POST /api/items/, PATCH/DELETE /api/items/{id}/
- **Tables**: app_item
- **Validation**: Unique SKU per org, required fields

### Feature: Stock Operations
- **Purpose**: Post stock transactions (RECEIPT, ISSUE, OPENING, RETURN, ADJUSTMENT)
- **Roles**: Super Admin, users with STOCK_IN/STOCK_OUT
- **UI**: Inventory page (sidebar nav: inventory)
- **API**: GET /api/inventory/, POST /api/stock/
- **Tables**: app_inventorytransaction, app_inventorybalance, app_inventoryunit, app_inventoryidentifier
- **Validation**: Not enough stock for ISSUE, warehouse scope check
- **Security**: Organization and warehouse scoping
- **Tests**: test_negative_stock_rejected, test_stock_ledger_and_balance

### Feature: Inventory Units
- **Purpose**: Manage serialized inventory units
- **Roles**: Authenticated users
- **API**: GET /api/inventory-units/, POST /api/inventory-units/

### Feature: Inventory Unit Tracking
- **Purpose**: Track serialized unit status history
- **Roles**: Authenticated users
- **API**: GET /api/inventory-unit-tracking/

### Feature: Stock Balances
- **Purpose**: View current stock levels by item/warehouse/location
- **Roles**: Authenticated users with warehouse scope
- **UI**: Stock Levels page (sidebar nav: stock)
- **API**: GET /api/stock/balances/
- **Tables**: app_inventorybalance
- **Features**: Filter by warehouse, item, category

### Feature: Detailed Search
- **Purpose**: Cross-warehouse stock search
- **Roles**: Authenticated users
- **UI**: DSearch page
- **API**: GET /api/dsearch/

### Feature: Scan Resolve
- **Purpose**: Resolve scanned barcodes/QR codes to inventory data
- **Roles**: Authenticated users
- **API**: POST /api/scan/resolve/

## Barcode & QR Management

### Feature: Bulk Barcode Generation
- **Purpose**: Generate sequential unique barcodes/QRs for items
- **Roles**: Authenticated users with ITEM_EDIT
- **UI**: Barcodes page (sidebar nav: barcodes)
- **API**: POST /api/barcode/bulk/
- **Tables**: app_inventoryunit, app_inventoryidentifier, app_barcodegenerationrecord
- **Validation**: Item must be SERIALIZED or LOT tracking mode
- **Tests**: BarcodeGenerationHistoryTests

### Feature: Barcode Image
- **Purpose**: Generate printable barcode image (PDF)
- **Roles**: All (AllowAny) — public endpoint
- **API**: GET /api/barcode/{identifier}/
- **Security**: Publicly accessible (no auth required)

### Feature: QR Code Image
- **Purpose**: Generate printable QR code image (PDF)
- **Roles**: All (AllowAny) — public endpoint
- **API**: GET /api/qr/{identifier}/

### Feature: Barcode Generation History
- **Purpose**: Track barcode generation history per organization
- **Roles**: Authenticated users
- **API**: GET /api/barcode/generation-history/
- **Tables**: app_barcodegenerationrecord
- **Tests**: test_history_after_generation, test_history_cross_org_isolation, test_history_multiple_generations, test_history_records_qr_generation, test_history_unauthenticated

### Feature: Labels
- **Purpose**: Generate single and bulk labels
- **Roles**: Authenticated users
- **API**: POST /api/labels/, GET /api/labels/bulk/

## Workflow: Requisitions

### Feature: Requisition Creation
- **Purpose**: Create requisition for items from a warehouse
- **Roles**: Authenticated users with REQUISITION_CREATE
- **UI**: Requisitions page (sidebar nav: requisitions)
- **API**: POST /api/requisitions/
- **Tables**: app_requisition, app_requisitionline

### Feature: Requisition Actions
- **Purpose**: Approve, Reject, Cancel requisitions
- **Roles**: REQUISITION_APPROVE for approve, requester for cancel
- **API**: POST /api/requisitions/{id}/{action}/
- **Tables**: app_approvalaction
- **Validation**: Approval reserves stock, requires sufficient available inventory

### Feature: Requisition Issue
- **Purpose**: Physically issue items from stock for approved requisitions
- **Roles**: STOCK_OUT permission
- **API**: POST /api/requisitions/{id}/issue/

## Workflow: Transfers

### Feature: Transfer Creation
- **Purpose**: Create inter-warehouse transfer
- **Roles**: TRANSFER_CREATE
- **UI**: Transfers page
- **API**: POST /api/transfers/

### Feature: Transfer Actions
- **Purpose**: Approve, dispatch, receive, cancel transfers
- **Roles**: TRANSFER_APPROVE, TRANSFER_RECEIVE
- **API**: POST /api/transfers/{id}/{action}/

## Workflow: Audits

### Feature: Physical Audit
- **Purpose**: Create and manage physical stock audits
- **Roles**: AUDIT_CREATE, AUDIT_PERFORM, AUDIT_APPROVE
- **UI**: Audits page (sidebar nav: audits)
- **API**: POST /api/audits/, POST /api/audits/{id}/{action}/

## Reorders & Putaway

### Feature: Reorder Policy
- **Purpose**: Configure reorder points and quantities per item/warehouse
- **Roles**: SETTINGS_MANAGE
- **UI**: Reorder page
- **API**: POST /api/reorder/

### Feature: Putaway Recommendations
- **Purpose**: Get recommended storage locations for items
- **Roles**: Authenticated users
- **API**: POST /api/putaway/

## Dashboard & Reporting

### Feature: Dashboard
- **Purpose**: View inventory metrics and charts
- **Roles**: DASHBOARD_VIEW
- **UI**: Dashboard page (sidebar nav: dashboard)
- **API**: GET /api/dashboard/

### Feature: Inventory Report
- **Purpose**: Generate exportable inventory reports (CSV/XLSX/PDF)
- **Roles**: REPORT_VIEW, REPORT_EXPORT
- **UI**: Reports page (sidebar nav: reports)
- **API**: GET/POST /api/reports/inventory/, POST /api/reports/monthly-snapshot/
- **Tables**: app_reportexecution
- **Tests**: DashboardReportingTests

### Feature: Monthly Snapshot
- **Purpose**: Create monthly inventory snapshots for historical analysis
- **Roles**: REPORT_EXPORT
- **API**: POST /api/reports/monthly-snapshot/

## Hardware Integration

### Feature: Hardware Devices
- **Purpose**: Register and manage hardware devices (barcode scanners, RFID readers, BLE gateways)
- **Roles**: Authenticated users
- **UI**: Hardware page (sidebar nav: hardware)
- **API**: GET/POST /api/hardware/devices/

### Feature: Hardware Events
- **Purpose**: Record and process hardware detection events
- **Roles**: Authenticated users (or device auth)
- **API**: POST /api/hardware/events/

## Notifications & Communications

### Feature: Notifications
- **Purpose**: View and manage system notifications
- **Roles**: Authenticated users
- **UI**: Notifications page (sidebar nav: notifications)
- **API**: GET/PATCH /api/notifications/

## Audit & History

### Feature: Audit Log
- **Purpose**: View audit trail of all operations
- **Roles**: AUDIT_LOG_VIEW, Super Admin
- **UI**: Login History page
- **API**: GET /api/audit-log/
- **Tables**: app_auditlog

### Feature: Login History
- **Purpose**: Track login sessions and security events
- **Roles**: Super Admin, users with USER_VIEW (all sessions) / regular users (own sessions only)
- **UI**: Login History page
- **API**: GET /api/login-history/
- **Tables**: app_loginsession

### Feature: Security Events
- **Purpose**: View security-related events (lockouts, failed logins, sensitive access)
- **Roles**: Authenticated users (NO permission check)
- **API**: GET /api/security-events/
- **Security Concern**: No authorization beyond authentication

## Settings & Configuration

### Feature: System Settings
- **Purpose**: Configure system settings
- **Roles**: SETTINGS_MANAGE
- **UI**: Settings page
- **API**: GET/POST /api/settings/

### Feature: Email Configuration
- **Purpose**: Configure SMTP/email settings
- **Roles**: SETTINGS_MANAGE
- **API**: GET/POST /api/settings/email/
- **Security**: Email credentials stored encrypted (Fernet)

### Feature: Sensitive Settings
- **Purpose**: View sensitive configuration (masked)
- **Roles**: Authenticated users (NO permission check)
- **API**: GET /api/settings/sensitive/
- **Security Concern**: No authorization beyond authentication, masks values but exposes keys

## Advanced Features

### Feature: Import Processing
- **Purpose**: Import data via CSV/Excel files
- **Roles**: Authenticated users
- **API**: GET/POST /api/imports/, POST /api/imports/{id}/process/

### Feature: Integrations
- **Purpose**: Manage external system integrations
- **Roles**: SETTINGS_MANAGE
- **API**: GET/POST /api/integrations/, /api/integrations/mappings/

### Feature: AI Insights
- **Purpose**: Generate AI-powered inventory insights
- **Roles**: STOCK_VIEW
- **API**: GET/POST /api/ai/insights/

### Feature: Gate Passes
- **Purpose**: Manage gate passes for inventory movement
- **Roles**: Authenticated users
- **API**: POST /api/gate-passes/, /api/gate-passes/{id}/{action}/

### Feature: Warehouse Tasks
- **Purpose**: Manage warehouse operations tasks
- **Roles**: Authenticated users
- **API**: GET /api/warehouse-tasks/, /api/warehouse-tasks/{id}/{action}/

### Feature: Picking/Packing Lists
- **Purpose**: Manage picking and packing workflows
- **Roles**: Authenticated users
- **API**: /api/picking-lists/, /api/packing-lists/

### Feature: Kits, Pallets, Containers
- **Purpose**: Manage logistics entities
- **Roles**: Authenticated users
- **API**: /api/kits/, /api/pallets/, /api/containers/

### Feature: Batch Labels
- **Purpose**: Generate batch labels for production runs
- **Roles**: Authenticated users
- **API**: POST /api/batch-labels/, /api/batch-labels/{id}/{action}/

### Feature: Cycle Counts
- **Purpose**: Manage cycle counting workflows
- **Roles**: Authenticated users
- **API**: POST /api/cycle-counts/, /api/cycle-counts/{id}/{action}/

### Feature: OTP
- **Purpose**: One-time password for login verification
- **Roles**: AllowAny (unauthenticated)
- **API**: POST /api/otp/, /api/otp/verify/
