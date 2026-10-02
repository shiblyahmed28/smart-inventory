# API Test Matrix

## Authentication Endpoints

| Method | Endpoint | Auth | Permission | Parameters | Test Status |
|--------|----------|------|------------|------------|-------------|
| GET | /api/auth/csrf/ | None | None | None | PASS |
| POST | /api/auth/login/ | None | None | username, password | PASS |
| POST | /api/auth/logout/ | Session | None | None | PASS |
| GET | /api/auth/me/ | Session | None | None | PASS |
| POST | /api/auth/password-reset/request/ | None | None | email | PASS |
| POST | /api/auth/password-reset/confirm/ | None | None | token, new_password | PASS |

## User Management

| Method | Endpoint | Auth | Permission | Parameters | Test Status |
|--------|----------|------|------------|------------|-------------|
| GET | /api/users/ | Session | USER_VIEW or super admin | None | PASS |
| POST | /api/users/ | Session | USER_CREATE or super admin | username, email, password, first_name, last_name | PASS |
| PATCH | /api/users/{id}/ | Session | USER_EDIT or super admin | email, first_name, last_name, is_active, password | PASS (whitelisted fields) |
| DELETE | /api/users/{id}/ | Session | USER_EDIT or super admin | None | PASS |
| POST | /api/users/{id}/force-logout/ | Session | USER_EDIT or super admin | None | PASS |

## Role Management

| Method | Endpoint | Auth | Permission | Parameters | Test Status |
|--------|----------|------|------------|------------|-------------|
| GET | /api/roles/ | Session | None (any authenticated) | None | **FAIL** — no permission check |
| POST | /api/roles/ | Session | None (any authenticated) | code, name_en, name_bn, permissions, warehouses | **FAIL** — no permission check |
| PATCH | /api/roles/{id}/ | Session | None (any authenticated) | code, name_en, name_bn, permissions, warehouses | **FAIL** — no permission check |
| DELETE | /api/roles/{id}/ | Session | None (any authenticated) | None | **FAIL** — no permission check |

## Role Assignments

| Method | Endpoint | Auth | Permission | Parameters | Test Status |
|--------|----------|------|------------|------------|-------------|
| POST | /api/role-assignments/ | Session | USER_EDIT or super admin | user_id, role_id, warehouse_id | PASS |

## Permissions

| Method | Endpoint | Auth | Permission | Parameters | Test Status |
|--------|----------|------|------------|------------|-------------|
| GET | /api/permissions/ | Session | None (any authenticated) | None | WARN — should require admin |

## Warehouse Management

| Method | Endpoint | Auth | Permission | Parameters | Test Status |
|--------|----------|------|------------|------------|-------------|
| GET | /api/warehouses/ | Session | WAREHOUSE_VIEW or super admin | None | PASS |
| POST | /api/warehouses/ | Session | WAREHOUSE_CREATE or super admin | code, name_en, name_bn | PASS |
| PATCH | /api/warehouses/{id}/ | Session | WAREHOUSE_EDIT or super admin | code, name_en, name_bn, address | PASS |

## Location Management

| Method | Endpoint | Auth | Permission | Parameters | Test Status |
|--------|----------|------|------------|------------|-------------|
| GET | /api/locations/ | Session | SETTINGS_MANAGE | None | PASS |
| POST | /api/locations/ | Session | SETTINGS_MANAGE | warehouse, code, name_en, location_type | PASS |

## Items & Master Data

| Method | Endpoint | Auth | Permission | Parameters | Test Status |
|--------|----------|------|------------|------------|-------------|
| GET | /api/items/ | Session | ITEM_VIEW or super admin | None | PASS |
| POST | /api/items/ | Session | ITEM_CREATE or super admin | sku, name_en, category, item_type, brand | PASS |
| PATCH | /api/items/{id}/ | Session | ITEM_EDIT or super admin | sku, name_en, category, item_type, brand | PASS (whitelisted fields) |
| GET | /api/categories/ | Session | SETTINGS_MANAGE or super admin | None | PASS |
| POST | /api/categories/ | Session | SETTINGS_MANAGE or super admin | code, name_en, name_bn | PASS |
| GET | /api/brands/ | Session | SETTINGS_MANAGE or super admin | None | PASS |
| GET | /api/uoms/ | Session | SETTINGS_MANAGE or super admin | None | PASS |
| GET | /api/item-types/ | Session | SETTINGS_MANAGE or super admin | None | PASS |
| GET | /api/suppliers/ | Session | SETTINGS_MANAGE or super admin | None | PASS |

## Inventory

| Method | Endpoint | Auth | Permission | Parameters | Test Status |
|--------|----------|------|------------|------------|-------------|
| GET | /api/inventory/ | Session | STOCK_VIEW | None | PASS |
| POST | /api/stock/ | Session | STOCK_IN/STOCK_OUT (by operation) | operation, warehouse_id, item_id, quantity | **PASS** — but warehouse not filtered by org |
| GET | /api/stock/balances/ | Session | None | warehouse_id, item_id | PASS |
| GET | /api/inventory-units/ | Session | None | None | PASS |
| POST | /api/inventory-units/ | Session | None | item_id, quantity, warehouse_id | PASS |
| GET | /api/inventory-unit-tracking/ | Session | None | None | PASS |

## Barcode & QR

| Method | Endpoint | Auth | Permission | Parameters | Test Status |
|--------|----------|------|------------|------------|-------------|
| POST | /api/barcode/bulk/ | Session | ITEM_EDIT or super admin | item_id, warehouse_id, quantity | PASS |
| GET | /api/barcode/generation-history/ | Session | None | None | PASS (org-scoped) |
| GET | /api/barcode/{identifier}/ | AllowAny | None | identifier | **WARN** — public endpoint |
| GET | /api/qr/{identifier}/ | AllowAny | None | identifier | **WARN** — public endpoint |
| POST | /api/labels/ | Session | None | item_id, quantity | PASS |
| GET | /api/labels/bulk/ | Session | None | item_id, warehouse_id, count | PASS |

## Workflows

### Requisitions

| Method | Endpoint | Auth | Permission | Parameters | Test Status |
|--------|----------|------|------------|------------|-------------|
| GET | /api/requisitions/ | Session | REQUISITION_VIEW or super admin | None | PASS |
| POST | /api/requisitions/ | Session | REQUISITION_CREATE | warehouse_id, lines[] | PASS |
| POST | /api/requisitions/{id}/{action}/ | Session | REQUISITION_APPROVE (approve) | action in [APPROVE, REJECT, CANCEL] | PASS |
| POST | /api/requisitions/{id}/issue/ | Session | STOCK_OUT | None | PASS |

### Transfers

| Method | Endpoint | Auth | Permission | Parameters | Test Status |
|--------|----------|------|------------|------------|-------------|
| GET | /api/transfers/ | Session | None | None | PASS |
| POST | /api/transfers/ | Session | TRANSFER_CREATE | source_warehouse_id, destination_warehouse_id, lines[] | PASS |
| POST | /api/transfers/{id}/{action}/ | Session | TRANSFER_APPROVE, TRANSFER_RECEIVE | action in [APPROVE, DISPATCH, RECEIVE, CANCEL] | PASS |

### Audits

| Method | Endpoint | Auth | Permission | Parameters | Test Status |
|--------|----------|------|------------|------------|-------------|
| GET | /api/audits/ | Session | None | None | PASS |
| POST | /api/audits/ | Session | AUDIT_CREATE | warehouse_id, auditor_ids[] | PASS |
| POST | /api/audits/{id}/{action}/ | Session | AUDIT_PERFORM, AUDIT_APPROVE | action in [START, SUBMIT, APPROVE, REJECT] | PASS |

### Reordering

| Method | Endpoint | Auth | Permission | Parameters | Test Status |
|--------|----------|------|------------|------------|-------------|
| GET | /api/reorder/ | Session | SETTINGS_MANAGE | None | PASS |
| POST | /api/reorder/ | Session | SETTINGS_MANAGE | item_id, warehouse_id, reorder_point | PASS |

## Reporting

| Method | Endpoint | Auth | Permission | Parameters | Test Status |
|--------|----------|------|------------|------------|-------------|
| GET | /api/dashboard/ | Session | DASHBOARD_VIEW | None | PASS |
| GET | /api/reports/inventory/ | Session | REPORT_VIEW | None | PASS |
| POST | /api/reports/inventory/ | Session | REPORT_EXPORT | format, columns | PASS |
| POST | /api/reports/monthly-snapshot/ | Session | REPORT_EXPORT | None | PASS |

## Notifications & History

| Method | Endpoint | Auth | Permission | Parameters | Test Status |
|--------|----------|------|------------|------------|-------------|
| GET | /api/notifications/ | Session | None | None | PASS |
| PATCH | /api/notifications/{id}/ | Session | None | is_read | PASS |
| GET | /api/login-history/ | Session | USER_VIEW (all) / self only | None | PASS |
| GET | /api/security-events/ | Session | **None (no check)** | None | **FAIL** — no permission check |
| GET | /api/audit-log/ | Session | AUDIT_LOG_VIEW or super admin | None | PASS |

## Settings

| Method | Endpoint | Auth | Permission | Parameters | Test Status |
|--------|----------|------|------------|------------|-------------|
| GET | /api/settings/ | Session | SETTINGS_VIEW or super admin | None | PASS |
| POST | /api/settings/ | Session | SETTINGS_MANAGE or super admin | key, value | PASS |
| GET | /api/settings/email/ | Session | SETTINGS_MANAGE or super admin | None | PASS |
| POST | /api/settings/email/ | Session | SETTINGS_MANAGE or super admin | smtp_host, smtp_port, username, password | PASS |
| GET | /api/settings/sensitive/ | Session | **None (no check)** | None | **FAIL** — no permission check |

## Hardware

| Method | Endpoint | Auth | Permission | Parameters | Test Status |
|--------|----------|------|------------|------------|-------------|
| GET | /api/hardware/devices/ | Session | None | None | PASS |
| POST | /api/hardware/devices/ | Session | None | name, device_type, manufacturer | PASS |
| POST | /api/hardware/events/ | Session | None | device_id, event_type, identifier_type, identifier_value | PASS |

## Imports & Integrations

| Method | Endpoint | Auth | Permission | Parameters | Test Status |
|--------|----------|------|------------|------------|-------------|
| GET | /api/imports/ | Session | None | None | PASS |
| POST | /api/imports/ | Session | None | file, import_type | PASS |
| GET | /api/integrations/ | Session | SETTINGS_MANAGE | None | PASS |
| POST | /api/integrations/mappings/ | Session | SETTINGS_MANAGE | external_system_id, external_item_id, internal_item_id | PASS |
| POST | /api/imports/{id}/process/ | Session | SETTINGS_MANAGE | None | PASS |

## AI & Advanced

| Method | Endpoint | Auth | Permission | Parameters | Test Status |
|--------|----------|------|------------|------------|-------------|
| GET | /api/ai/insights/ | Session | STOCK_VIEW | None | PASS |
| POST | /api/ai/insights/ | Session | STOCK_VIEW | type, warehouse_id, item_id | PASS |

## Health

| Method | Endpoint | Auth | Permission | Parameters | Test Status |
|--------|----------|------|------------|------------|-------------|
| GET | /api/health/ | AllowAny | None | None | PASS |
| GET | /api/health/readiness/ | AllowAny | None | None | PASS |
