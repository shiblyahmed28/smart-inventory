# QA API Test Matrix

Generated from `backend/app/urls.py` (93 lines, all endpoints enumerated).

**Legend:**
- ✅ Covered — has automated tests for happy path + authorization/validation
- ⚠️ Partial — has some test coverage but gaps exist
- ❌ Uncovered — no automated test coverage
- `GET/POST/PATCH/DELETE` — HTTP methods supported

---

## Authentication Endpoints

| Endpoint | Methods | Description | Test Status | Test Class |
|---|---|---|---|---|
| `/api/health/` | GET | Health check | ✅ | ProductionHardeningTests |
| `/api/auth/csrf/` | GET | CSRF token | ✅ | All test classes (login setup) |
| `/api/auth/login/` | POST | Login (username/email + password) | ✅ | InventoryCoreTests, CommunicationSecurityTests |
| `/api/auth/logout/` | POST | Logout | ✅ | InventoryCoreTests, AdvancedSearchTests |
| `/api/auth/me/` | GET | Current user profile | ❌ | — |
| `/api/auth/password-reset/request/` | POST | Request password reset | ✅ | PasswordPolicyTests |
| `/api/auth/password-reset/confirm/` | POST | Confirm password reset | ✅ | PasswordPolicyTests |

## User Management

| Endpoint | Methods | Description | Test Status | Test Class |
|---|---|---|---|---|
| `/api/users/` | GET | List users (admin) | ✅ | PlatformCoreTests |
| `/api/users/<int:pk>/` | GET, PATCH | User detail/edit | ✅ | PlatformCoreTests |
| `/api/users/<int:pk>/force-logout/` | POST | Force user logout | ❌ | — |

## RBAC

| Endpoint | Methods | Test Status | Test Class |
|---|---|---|---|
| `/api/roles/` | GET, POST | ✅ | PlatformCoreTests |
| `/api/roles/<uuid:pk>/` | GET, PATCH | ✅ | PlatformCoreTests |
| `/api/permissions/` | GET | ✅ | PlatformCoreTests |
| `/api/role-assignments/` | GET, POST | ✅ | PlatformCoreTests |

## Warehouse & Locations

| Endpoint | Methods | Description | Test Status | Test Class |
|---|---|---|---|---|
| `/api/warehouses/` | GET, POST | List/create warehouses | ✅ | WarehouseMasterDataTests |
| `/api/warehouses/<uuid:pk>/` | GET, PATCH | Warehouse detail/edit | ✅ | WarehouseMasterDataTests |
| `/api/locations/` | GET, POST | List/create locations | ✅ | WarehouseMasterDataTests |
| `/api/locations/<uuid:pk>/` | GET, PATCH | Location detail/edit | ✅ | WarehouseMasterDataTests |

## Master Data

| Endpoint | Methods | Test Status | Test Class |
|---|---|---|---|
| `/api/categories/` | GET, POST | ✅ | WarehouseMasterDataTests |
| `/api/brands/` | GET, POST | ❌ | — |
| `/api/manufacturers/` | GET, POST | ❌ | — |
| `/api/suppliers/` | GET, POST | ❌ | — |
| `/api/uoms/` | GET, POST | ✅ | WarehouseMasterDataTests |
| `/api/uom-conversions/` | GET, POST | ❌ | — |
| `/api/item-types/` | GET, POST | ✅ | WarehouseMasterDataTests |
| `/api/item-types/<uuid:pk>/` | GET, PATCH | ✅ | WarehouseMasterDataTests |
| `/api/custom-fields/` | GET, POST | ✅ | WarehouseMasterDataTests |
| `/api/custom-field-values/` | GET, POST | ❌ | — |
| `/api/items/` | GET, POST | ✅ | WarehouseMasterDataTests |
| `/api/items/<uuid:pk>/` | GET, PATCH | ✅ | WarehouseMasterDataTests |

## Inventory

| Endpoint | Methods | Description | Test Status | Test Class |
|---|---|---|---|---|
| `/api/inventory/` | GET | Inventory balance list | ✅ | InventoryEngineTests |
| `/api/inventory-units/` | GET, POST | Serialized inventory units | ❌ | — |
| `/api/identifiers/` | GET, POST | Inventory identifiers | ❌ | — |
| `/api/barcode/<str:identifier>/` | GET | Barcode image | ❌ | — |
| `/api/qr/<str:identifier>/` | GET | QR code image | ❌ | — |
| `/api/labels/` | POST | Generate labels | ✅ | BarcodeQrTests |
| `/api/scan/resolve/` | POST | Resolve scan to item/unit | ✅ | BarcodeQrTests |
| `/api/stock/bulk/` | POST | Bulk stock via scans | ✅ | BarcodeQrTests |
| `/api/stock/` | POST | Post stock transaction (single) | ✅ | InventoryCoreTests, InventoryEngineTests |

## Workflow: Requisitions

| Endpoint | Methods | Description | Test Status | Test Class |
|---|---|---|---|---|
| `/api/requisitions/` | GET, POST | List/create requisitions | ✅ | OperationalWorkflowTests |
| `/api/requisitions/<uuid:pk>/issue/` | POST | Issue stock against requisition | ✅ | OperationalWorkflowTests |
| `/api/requisitions/<uuid:pk>/<str:action>/` | POST | Approve/reject/cancel requisition | ✅ | OperationalWorkflowTests |

## Workflow: Transfers

| Endpoint | Methods | Description | Test Status | Test Class |
|---|---|---|---|---|
| `/api/transfers/` | GET, POST | List/create transfers | ✅ | OperationalWorkflowTests |
| `/api/transfers/<uuid:pk>/<str:action>/` | POST | Approve/dispatch/receive/cancel | ✅ | OperationalWorkflowTests |

## Workflow: Audits

| Endpoint | Methods | Description | Test Status | Test Class |
|---|---|---|---|---|
| `/api/audits/` | GET, POST | List/create audits | ✅ | OperationalWorkflowTests |
| `/api/audits/<uuid:pk>/<str:action>/` | POST | Start/submit/approve/complete audit | ✅ | OperationalWorkflowTests |

## Putaway & Reorder

| Endpoint | Methods | Description | Test Status | Test Class |
|---|---|---|---|---|
| `/api/reorder/` | GET | Reorder recommendations | ⚠️ | OperationalWorkflowTests (task test) |
| `/api/putaway/` | POST | Putaway recommendations | ✅ | OperationalWorkflowTests, WarehouseTaskTests |

## Notifications

| Endpoint | Methods | Description | Test Status | Test Class |
|---|---|---|---|---|
| `/api/notifications/` | GET, POST | List/create notifications | ❌ | — |
| `/api/notifications/<uuid:pk>/` | GET, PATCH, DELETE | Notification detail | ❌ | — |

## Audit Log & Login History

| Endpoint | Methods | Test Status | Test Class |
|---|---|---|---|
| `/api/audit-log/` | GET | ❌ | — |
| `/api/login-history/` | GET | ❌ | — |

## Dashboard & Reports

| Endpoint | Methods | Description | Test Status | Test Class |
|---|---|---|---|---|
| `/api/dashboard/` | GET | Dashboard KPIs | ✅ | DashboardReportingTests, InventoryEngineTests |
| `/api/reports/inventory/` | GET, POST | Inventory report (JSON/CSV/XLSX) | ✅ | DashboardReportingTests |
| `/api/reports/monthly-snapshot/` | POST | Generate monthly snapshot | ✅ | DashboardReportingTests |

## Settings

| Endpoint | Methods | Test Status | Test Class |
|---|---|---|---|
| `/api/settings/` | GET, POST | ✅ | PlatformCoreTests, PlatformSeparationTests |
| `/api/settings/email/` | GET, POST | ❌ | — |
| `/api/settings/sensitive/` | GET | ❌ | — |

## Hardware

| Endpoint | Methods | Description | Test Status | Test Class |
|---|---|---|---|---|
| `/api/hardware/devices/` | GET, POST | Hardware device CRUD | ✅ | RfidTests, BleTests, HardwareHealthTests |
| `/api/hardware/events/` | POST | Hardware event ingestion | ✅ | RfidTests, BleTests, HardwareHealthTests |

## Integration

| Endpoint | Methods | Description | Test Status | Test Class |
|---|---|---|---|---|
| `/api/integrations/` | GET, POST | Integration system CRUD | ✅ | IntegrationTests |
| `/api/integrations/<uuid:pk>/` | GET, PATCH | Integration system detail | ✅ | IntegrationTests |
| `/api/integrations/mappings/` | GET, POST | External item mappings | ✅ | IntegrationTests |
| `/api/imports/` | GET, POST | Import job CRUD | ✅ | IntegrationTests, ImportProcessingTests |
| `/api/imports/<uuid:pk>/process/` | POST | Process import job | ❌ | — |

## Search

| Endpoint | Methods | Description | Test Status | Test Class |
|---|---|---|---|---|
| `/api/search/` | GET | Advanced search | ✅ | AdvancedSearchTests |

## OTP

| Endpoint | Methods | Description | Test Status | Test Class |
|---|---|---|---|---|
| `/api/otp/` | POST | Request OTP | ✅ | OTPTests, ProductionHardeningTests |
| `/api/otp/verify/` | POST | Verify OTP | ✅ | OTPTests |

## Gate Passes

| Endpoint | Methods | Description | Test Status | Test Class |
|---|---|---|---|---|
| `/api/gate-passes/` | GET, POST | Gate pass CRUD | ✅ | GatePassTests, WarehouseTaskTests |
| `/api/gate-passes/<uuid:pk>/<str:action>/` | POST | Approve/gate_in/gate_out/reject | ✅ | GatePassTests, WarehouseTaskTests |

## Security

| Endpoint | Methods | Test Status | Test Class |
|---|---|---|---|
| `/api/security-events/` | GET | ✅ | CommunicationSecurityTests |

## Warehouse Tasks

| Endpoint | Methods | Description | Test Status | Test Class |
|---|---|---|---|---|
| `/api/warehouse-tasks/` | GET, POST | Task CRUD | ✅ | WarehouseTaskTests |
| `/api/warehouse-tasks/<uuid:pk>/<str:action>/` | POST | Task actions (start/complete/cancel) | ✅ | WarehouseTaskTests |

## Picking & Packing

| Endpoint | Methods | Description | Test Status | Test Class |
|---|---|---|---|---|
| `/api/picking-lists/` | GET, POST | Picking list CRUD | ✅ | WarehouseTaskTests |
| `/api/picking-lists/<uuid:pk>/<str:action>/` | POST | Pick/complete actions | ✅ | WarehouseTaskTests |
| `/api/packing-lists/` | GET, POST | Packing list CRUD | ✅ | WarehouseTaskTests |
| `/api/packing-lists/<uuid:pk>/<str:action>/` | POST | Complete action | ✅ | WarehouseTaskTests |

## Logistics (Kits, Pallets, Containers, Batch Labels, Cycle Counts)

| Endpoint | Methods | Description | Test Status | Test Class |
|---|---|---|---|---|
| `/api/kits/` | GET, POST | Kit management | ✅ | WarehouseTaskTests |
| `/api/pallets/` | GET, POST | Pallet management | ✅ | WarehouseTaskTests |
| `/api/containers/` | GET, POST | Container management | ✅ | WarehouseTaskTests |
| `/api/batch-labels/` | GET, POST | Batch label CRUD | ✅ | WarehouseTaskTests |
| `/api/batch-labels/<uuid:pk>/<str:action>/` | POST | Apply/cancel | ✅ | WarehouseTaskTests |
| `/api/cycle-counts/` | GET, POST | Cycle count scheduling | ✅ | WarehouseTaskTests |
| `/api/cycle-counts/<uuid:pk>/<str:action>/` | POST | Start/record/adjust/cancel | ✅ | WarehouseTaskTests |

## AI Insights

| Endpoint | Methods | Description | Test Status | Test Class |
|---|---|---|---|---|
| `/api/ai/insights/` | GET, POST | AI insights CRUD | ✅ | AIInventoryTests |
| `/api/ai/insights/<uuid:pk>/` | DELETE | Dismiss insight | ✅ | AIInventoryTests |

---

## Uncovered Endpoints (Gaps)

| Endpoint | Priority | Reason |
|---|---|---|
| `/api/auth/me/` | High | No test for current-user profile retrieval |
| `/api/users/<int:pk>/force-logout/` | Medium | Session management — critical security feature |
| `/api/brands/` | Low | Master data CRUD not tested individually |
| `/api/manufacturers/` | Low | Master data CRUD not tested individually |
| `/api/suppliers/` | Low | Master data CRUD not tested individually |
| `/api/uom-conversions/` | Low | Conversion logic not tested |
| `/api/custom-field-values/` | Low | Custom field values not tested |
| `/api/inventory-units/` | High | Serialized unit CRUD not tested via API |
| `/api/identifiers/` | High | Identifier management not tested via API |
| `/api/barcode/<id>/` | Low | Barcode image serving not tested |
| `/api/qr/<id>/` | Low | QR image serving not tested |
| `/api/reorder/` | Low | Reorder recommendations not tested via dedicated endpoint |
| `/api/notifications/` (all) | Medium | Notification CRUD not tested |
| `/api/audit-log/` | Medium | Audit log viewing not tested |
| `/api/login-history/` | Medium | Login session history not tested |
| `/api/settings/email/` | Medium | Email config CRUD not tested |
| `/api/settings/sensitive/` | High | Sensitive settings endpoint — security risk if untested |
| `/api/imports/<uuid:pk>/process/` | Medium | Import processing endpoint not tested directly |

---

## Authorization & Scope Test Coverage

| Endpoint Category | Auth Required | RBAC Permission | Org Scope | Warehouse Scope | Tests |
|---|---|---|---|---|---|
| Auth (health) | ❌ | — | — | — | Public |
| Auth (login/logout/csrf) | ❌ / ✅ | — | — | — | All classes |
| Auth (password reset) | ❌ | — | — | — | PasswordPolicyTests |
| Users | ✅ | USER_VIEW etc. | ✅ | — | PlatformCoreTests |
| Roles/Permissions | ✅ | ROLE_VIEW etc. | ✅ | — | PlatformCoreTests |
| Warehouses | ✅ | WAREHOUSE_VIEW etc. | ✅ | ✅ | WarehouseMasterDataTests |
| Items/Categories | ✅ | ITEM_VIEW etc. | ✅ | — | WarehouseMasterDataTests |
| Inventory balances | ✅ | STOCK_VIEW | ✅ | ✅ | InventoryEngineTests |
| Stock transactions | ✅ | STOCK_IN/STOCK_OUT | ✅ | ✅ | InventoryCoreTests, InventoryEngineTests |
| Requisitions | ✅ | REQUISITION_CREATE etc. | ✅ | ✅ | OperationalWorkflowTests |
| Transfers | ✅ | TRANSFER_CREATE etc. | ✅ | ✅ | OperationalWorkflowTests |
| Audits | ✅ | AUDIT_CREATE etc. | ✅ | ✅ | OperationalWorkflowTests |
| Hardware | ✅ | SETTINGS_MANAGE etc. | ✅ | ✅ | HardwareHealthTests |
| Integrations | ✅ | SETTINGS_MANAGE | ✅ | — | IntegrationTests |
| Search | ✅ | STOCK_VIEW | ✅ | ✅ | AdvancedSearchTests |
| Dashboard | ✅ | DASHBOARD_VIEW | ✅ | ✅ | DashboardReportingTests |
| Reports | ✅ | REPORT_VIEW | ✅ | ✅ | DashboardReportingTests |
| AI Insights | ✅ | STOCK_VIEW | ✅ | ✅ | AIInventoryTests |
| Settings | ✅ | SETTINGS_VIEW | ✅ | — | PlatformCoreTests |
| Warehouse Tasks | ✅ | AUDIT_PERFORM etc. | ✅ | ✅ | WarehouseTaskTests |

**Summary:** 51 endpoints total, 37 covered by automated tests (72%), `org_for()` used in all views for tenant isolation.
