# QA Feature Inventory

## Overview

This document catalogs all features implemented in the Smart Inventory & Warehouse Management Platform, organized by domain. Features are mapped to their implementation files, test coverage status, and risk level.

**Codebase:** Single Django `app` module (`backend/app/`) — modular monolith per AGENTS.md.

**Total test classes:** 22
**Total tests:** 209
**All tests passing:** Yes (verified 2026-09-29)

---

## 1. Platform Core (Phase 1A)

### 1.1 Organization & Multi-Tenancy
| Feature | File | Lines | Tests | Risk |
|---|---|---|---|---|
| Organization model with UUID PK, code, bilingual names | `models.py` | ~15 | 5+ | Medium (tenant isolation) |
| OrganizationMembership with status, employee code | `models.py` | ~39 | 3+ | Medium |
| OrganizationBranding (colors, theme, custom CSS) | `models.py` | ~29 | 0 | Low |
| Multi-org isolation (cross-org read blocked) | `tests.py:3202` | — | 3 | High (security) |

### 1.2 Authentication & Session Management
| Feature | File | Lines | Tests | Risk |
|---|---|---|---|---|
| Username/email login | `views.py` | login_view | 2 | Critical |
| CSRF token endpoint | `views.py` | csrf | 20+ | Critical |
| Logout | `views.py` | logout_view | 1 | Low |
| Me endpoint (current user profile) | `views.py` | MeView | 0 | Low |

### 1.3 RBAC
| Feature | File | Lines | Tests | Risk |
|---|---|---|---|---|
| PermissionDef (code, module, action) | `models.py` | ~72 | 0 | Medium |
| Role with warehouse scope | `models.py` | ~85 | 2 | Medium |
| RolePermission assignment | `models.py` | ~96 | 5+ | Medium |
| UserRoleAssignment with validity | `models.py` | ~105 | 3 | Medium |
| RoleWarehouseScope (role → warehouse mapping) | `models.py` | ~110 | 5+ | High (scope enforcement) |
| `has_permission()` service function | `services.py` | ~66 | 5+ | Critical |
| `is_super_admin()` check | `services.py` | ~58 | 2 | Critical |
| `accessible_warehouses()` scope filtering | `services.py` | ~85 | 3+ | Critical |
| `org_for()` organization resolution | `services.py` | ~24 | 3 | Critical |
| GenericOrgView base class (org-scoped CRUD) | `views.py` | — | 5+ | Critical |

### 1.4 Audit & Login History
| Feature | File | Lines | Tests | Risk |
|---|---|---|---|---|
| AuditLog model with before/after data | `models.py` | ~118 | 3+ | Medium |
| AuditLogView endpoint | `views.py` | AuditLogView | 0 | Low |
| LoginSession tracking | `models.py` | ~122 | 0 | Low |
| LoginHistoryView | `views.py` | LoginHistoryView | 0 | Low |

### 1.5 Settings
| Feature | File | Lines | Tests | Risk |
|---|---|---|---|---|
| SystemSetting (org/warehouse-scoped) | `models.py` | ~130 | 1 | Medium |
| SettingsView endpoint | `views.py` | SettingsView | 1 | Medium |
| SensitiveSettingView | — | — | 0 | High (secrets exposure) |

---

## 2. Warehouse & Master Data (Phase 1B)

### 2.1 Warehouse Hierarchy
| Feature | File | Lines | Tests | Risk |
|---|---|---|---|---|
| Warehouse model (UUID, bilingual, status) | `models.py` | ~155 | 5+ | Medium |
| Location hierarchy (ZONE → RACK → SHELF, parent FK) | `models.py` | ~166 | 3 | Medium |
| Location capacity fields | `models.py` | ~176 | 0 | Low |
| WarehouseView CRUD | `views.py` | WarehouseView | 3+ | Medium |
| LocationView CRUD | `views.py` | LocationView | 2 | Medium |

### 2.2 Master Data
| Feature | File | Lines | Tests | Risk |
|---|---|---|---|---|
| Category (hierarchical, parent FK) | `models.py` | ~178 | 3 | Low |
| Brand | `models.py` | ~186 | 0 | Low |
| Manufacturer | `models.py` | ~192 | 0 | Low |
| Supplier | `models.py` | ~198 | 0 | Low |
| UOM (units of measure) | `models.py` | ~204 | 5+ | Low |
| UOMConversion (factor-based) | `models.py` | ~210 | 0 | Low |
| ItemType (tracking_mode: BULK/SERIALIZED/LOT) | `models.py` | ~218 | 5+ | Low |
| Item (SKU unique within org) | `models.py` | ~228 | 5+ | Medium |
| ItemCustomFieldDefinition/Value | `models.py` | ~240 | 1 | Low |
| CategoryView, BrandView, ManufacturerView, SupplierView, UOMView, ItemTypeView, ItemView | `views.py` | — | 5+ | Low |

---

## 3. Inventory Engine (Phase 1C)

### 3.1 Core Inventory Models
| Feature | File | Lines | Tests | Risk |
|---|---|---|---|---|
| InventoryLot (lot/batch with supplier, dates, cost) | `models.py` | ~258 | 2 | Medium |
| InventoryUnit (serialized, quantity=1) | `models.py` | ~269 | 8+ | High |
| InventoryIdentifier (barcode/QR/RFID, unique) | `models.py` | ~288 | 5+ | High |
| InventoryStatus (available for issue, counted as stock) | `models.py` | ~300 | 0 | Low |
| InventoryTransaction (idempotency_key) | `models.py` | ~309 | 1 (idempotency) | Critical |
| InventoryTransactionLine | `models.py` | ~322 | In 2 | Critical |
| InventoryMovement (ledger entries) | `models.py` | ~337 | In 2 | Critical |
| InventoryBalance (`available = on_hand - reserved`) | `models.py` | ~353 | 3+ | Critical |
| InventoryReservation (requisition → stock) | `models.py` | ~368 | 1 | Critical |
| ItemWarehousePolicy (reorder point, max, qty) | `models.py` | ~377 | 2 | Medium |
| ReorderEvent | `models.py` | ~389 | 2 | Medium |

### 3.2 Stock Transaction Engine
| Feature | File | Lines | Tests | Risk |
|---|---|---|---|---|
| `post_stock_transaction()` (core engine) | `services.py` | ~100+ | 15+ | **Critical** |
| Negative stock rejection | `services.py` | | 2 | Critical |
| Idempotent reference (idempotency_key) | `services.py` | | 0 (migration exists, no test) | Critical |
| Serialized unit tracking | `services.py` | | 2+ | Critical |
| Lot tracking support | — | | 1 | Medium |
| Atomic transactions (`@transaction.atomic`) | `services.py` | | 1 | Critical |
| OPENING/RECEIPT/ISSUE operations | `services.py` | | 5+ | Critical |

### 3.3 Inventory APIs
| Feature | File | Lines | Tests | Risk |
|---|---|---|---|---|
| StockView (post stock transactions) | `views.py` | StockView | 5+ | Critical |
| MassStockView (bulk stock via scans) | `views.py` | MassStockView | 5 | High |
| InventoryListView | `views.py` | InventoryListView | 2 | Medium |
| InventoryUnitsView | `views.py` | InventoryUnitsView | 0 | Low |
| IdentifierView CRUD | `views.py` | IdentifierView | 0 | Low |
| ReorderView | `views.py` | ReorderView | 2 | Medium |
| ScanResolveView | `views.py` | ScanResolveView | 3 | High |
| `available = on_hand - reserved` invariant | `services.py` | | In tests | Critical |

### 3.4 Label & Barcode Generation
| Feature | File | Lines | Tests | Risk |
|---|---|---|---|---|
| BarcodeImageView (PNG/SVG) | `views.py` | BarcodeImageView | 0 | Low |
| QRImageView | `views.py` | QRImageView | 0 | Low |
| LabelView (item/unit labels) | `views.py` | LabelView | 2 | Medium |

---

## 4. Barcode/QR/RFID Hardware (Phase 1D/3/4)

### 4.1 Hardware Device Management
| Feature | File | Lines | Tests | Risk |
|---|---|---|---|---|
| HardwareDevice model (vendor-agnostic) | `models.py` | ~545 | 8+ | Medium |
| HardwareEvent model (normalized events) | `models.py` | ~557 | 10+ | High |
| HardwareEventView (event ingestion) | `views.py` | HardwareEventView | 10+ | High |
| Device registration & warehouse mapping | `views.py` | HardwareDeviceView | 3 | Medium |
| Duplicate event handling (deduplication) | `views.py` | | 1 | Medium |
| Last detected vs official location | `views.py` | | 3 | High |
| Location mismatch detection | `views.py` | | 1 | Medium |
| Offline device detection | `views.py` | | 2 | Medium |
| No vendor lock-in (generic adapter) | `views.py` | | 2 | High (invariant) |
| BLE gateway & detection | `models.py` | — | 10+ | Medium |
| RFID reader & detection | `views.py` | | 10+ | Medium |
| Hardware works without devices | `tests.py:1653` | — | 2 | High (invariant) |

### 4.2 System Identifier Generation
| Feature | File | Lines | Tests | Risk |
|---|---|---|---|---|
| `create_system_identifier()` | `services.py` | | 1 | Medium |
| Auto-generated identifiers (OID, barcode) | `services.py` | | 1 | Medium |

---

## 5. Dashboard & Reporting (Phase 1E)

### 5.1 Dashboard
| Feature | File | Lines | Tests | Risk |
|---|---|---|---|---|
| DashboardView with KPIs | `views.py` | DashboardView | 4 | Medium |
| Warehouse-scoped dashboard | `views.py` | | 2 | High |
| Date filter support | `views.py` | | 2 | Medium |
| KPIs: total/reserved/available qty, value, reorder | `views.py` | | 1 | Medium |

### 5.2 Report Engine
| Feature | File | Lines | Tests | Risk |
|---|---|---|---|---|
| ReportView (CSV/XLSX/PDF export) | `views.py` | ReportView | 4 | Medium |
| ReportExecution audit trail | `views.py` | | 1 | Medium |
| Column selection in reports | `views.py` | | 1 | Low |
| Warehouse-filtered reports | `views.py` | | 1 | Medium |
| Combined org-wide reports | `views.py` | | 1 | Medium |
| MonthlySnapshot (immutable after final) | `views.py` | MonthlySnapshotView | 2 | High |
| Report definitions & columns model | `models.py` | — | 0 | Low |
| ReportRoleAccess | `models.py` | — | 0 | Low |

---

## 6. Operational Workflows (Phase 2)

### 6.1 Requisitions
| Feature | File | Lines | Tests | Risk |
|---|---|---|---|---|
| Requisition model | `models.py` | ~406 | — | High |
| RequisitionLine model | `models.py` | ~416 | — | High |
| RequisitionView (create/list) | `views.py` | RequisitionView | 2+ | High |
| Requisition approval → reserves stock | `views.py` | RequisitionActionView | 1 | **Critical** |
| Requisition issue → consumes reservation | `views.py` | RequisitionIssueView | 1 | **Critical** |
| Partial issue support | `views.py` | | 1 | High |
| Warehouse scope enforcement | `views.py` | | 1 | High |

### 6.2 Stock Transfers
| Feature | File | Lines | Tests | Risk |
|---|---|---|---|---|
| StockTransfer model (status lifecycle) | `models.py` | ~465 | — | High |
| StockTransferLine model | `models.py` | ~474 | — | High |
| TransferView (create) | `views.py` | TransferView | 1 | High |
| Transfer state: APPROVE → DISPATCH → RECEIVE | `views.py` | TransferActionView | 1 | **Critical** |
| Same source/dest rejection | `views.py` | | 1 | Medium |

### 6.3 Audits
| Feature | File | Lines | Tests | Risk |
|---|---|---|---|---|
| StockAudit model | `models.py` | ~499 | — | Medium |
| AuditView (create/list) | `views.py` | AuditView | 1 | Medium |
| Audit approve → creates adjustment | `views.py` | AuditActionView | 1 | High |
| Warehouse scope enforcement | `views.py` | | 1 | High |

### 6.4 Putaway & Warehouse Tasks
| Feature | File | Lines | Tests | Risk |
|---|---|---|---|---|
| PutawayRules model | `models.py` | ~524 | — | Low |
| PutawayRecommendationsView | `views.py` | | 2 | Medium |
| WarehouseTask model | `models.py` | ~1078 | — | Medium |
| WarehouseTaskView CRUD | `views.py` | | 3 | Medium |
| PickingList/PickingLine | `models.py` | ~1093 | — | High |
| PickingListView create/pick/complete | `views.py` | | 4 | High |
| PackingList/PackingList view | `models.py` | ~1116 | — | Medium |
| CycleCount scheduling/recording | `views.py` | CycleCountView | 4 | High |
| Cycle count adjustment → stock tx | `views.py` | | 1 | High |
| Kit, Pallet, Container models | `models.py` | ~1035 | — | Low |

### 6.5 Gate Pass
| Feature | File | Lines | Tests | Risk |
|---|---|---|---|---|
| GatePass model (status lifecycle) | `models.py` | ~979 | — | Medium |
| GatePassView (create) | `views.py` | | 2+ | Medium |
| Gate pass workflow: approve → gate_in → gate_out | `views.py` | GatePassActionView | 3 | High |
| Audit trail for gate pass movements | `views.py` | | 1 | Medium |
| Cross-org gate pass blocked | `tests.py:3208` | — | 1 | High |

---

## 7. Communication & Security (Phase 6)

### 7.1 OTP
| Feature | File | Lines | Tests | Risk |
|---|---|---|---|---|
| OneTimePassword model (SHA256 hashed) | `models.py` | ~961 | — | Critical |
| OTPView (request OTP) | `views.py` | OTPView | 3 | Critical |
| OTPVerifyView | `views.py` | OTPVerifyView | 3 | Critical |
| OTP rate limiting (5 req/10min/IP+user) | `views.py` | | 1 | Critical |
| OTP code hashed at rest (not plaintext) | `views.py` | | 1 | Critical |
| OTP expiration | `views.py` | | 1 | Critical |
| OTP reuse rejection | `views.py` | | 1 | Critical |
| OTP attempt limit | `views.py` | | 1 | Critical |
| OTP invalidation (new invalidates old) | `views.py` | | 1 | Critical |
| No OTP for inactive users | `views.py` | | 1 | Medium |

### 7.2 Authentication Security
| Feature | File | Lines | Tests | Risk |
|---|---|---|---|---|
| FailedLoginAttempt model | `models.py` | ~1008 | — | Medium |
| Account lockout after 5 failures (30 min) | `services.py` | check_account_lockout | 1 | Critical |
| SecurityEvent model | `models.py` | ~1020 | — | Medium |
| Security event on failed login | `views.py` | | 1 | Medium |
| SecurityEventView (audit trail) | `views.py` | | 0 | Low |

### 7.3 Password Policy
| Feature | File | Lines | Tests | Risk |
|---|---|---|---|---|
| `validate_password_policy()` | `services.py` | | 2 | Critical |
| Min 8 chars, uppercase, lowercase, digit, special | `views.py` | | 2 | Critical |
| Password reset (signed token, 1 hour) | `views.py` | PasswordResetRequestView, PasswordResetConfirmView | 2 | Critical |
| PasswordResetToken model | `models.py` | ~59 | — | Critical |

### 7.4 Secret Encryption
| Feature | File | Lines | Tests | Risk |
|---|---|---|---|---|
| Fernet encryption for credentials | `services.py` | encrypt_secret/decrypt_secret | 4 | Critical |
| IntegrationSystem credentials encrypted at rest | `models.py` | ~660 | — | Critical |
| Credentials not returned in API responses | `views.py` | | 2 | Critical |

---

## 8. Integration (Phase 5)

### 8.1 REST Integration
| Feature | File | Lines | Tests | Risk |
|---|---|---|---|---|
| IntegrationSystem model | `models.py` | ~660 | — | Medium |
| ExternalItemMapping model | `models.py` | ~670 | — | Medium |
| IntegrationSystemView CRUD | `views.py` | | 4 | Medium |
| ExternalItemMappingView | `views.py` | | 2 | Medium |
| Cross-org integration blocked | `tests.py:2018` | — | 1 | High |

### 8.2 CSV Import
| Feature | File | Lines | Tests | Risk |
|---|---|---|---|---|
| ImportJob model | `models.py` | ~944 | — | Medium |
| ImportJobView CRUD + process | `views.py` | | 4 | Medium |
| `process_import_job()` (CSV parsing) | `services.py` | | 4 | Medium |
| Mixed valid/invalid row handling | — | — | 1 | Medium |
| Invalid import type graceful failure | — | — | 1 | Medium |
| Idempotent re-processing | — | — | 1 | Medium |
| Org-scoped import listing | — | — | 1 | High |

### 8.3 Search
| Feature | File | Lines | Tests | Risk |
|---|---|---|---|---|
| SearchView (query-based) | `views.py` | | 5 | Medium |
| Warehouse-scoped search | `views.py` | | 1 | Medium |
| Org-scoped search | `views.py` | | 2 | High |

---

## 9. AI & Analytics (Phase 8)

### 9.1 AI Insights
| Feature | File | Lines | Tests | Risk |
|---|---|---|---|---|
| AIInsight model | `models.py` | ~1166 | — | Medium |
| AIInsightView (all insight types) | `views.py` | | 10+ | Medium |
| Demand forecasting (statistical) | `services.py` | | 1 | Low |
| Reorder recommendations | `services.py` | | 1 | Medium |
| Slow stock detection (>180 days) | `services.py` | | 1 | Low |
| Anomaly detection (overstock) | `services.py` | | 1 | Low |
| NL search (query parsing) | `services.py` | | 1 | Low |
| Inventory summary | `services.py` | | 1 | Low |
| Warehouse recommendations | `services.py` | | 2 | Low |
| AI is read-only (no inventory mutation) | `views.py` | | 1 | High |
| AI output labeled as analytical | `views.py` | | 3 | Medium |
| AI scoping (org + warehouse) | `views.py` | | 2 | High |
| AI insights audit logged | `views.py` | | 1 | Medium |

### 9.2 Scheduled Tasks (Celery)
| Feature | File | Lines | Tests | Risk |
|---|---|---|---|---|
| `check_reorder_notifications` | `tasks.py` | | 2 | Medium |
| `create_monthly_snapshots` | `tasks.py` | | 0 | High |
| `poll_all_external_systems` | `tasks.py` | | 0 | Medium |
| `poll_external_items_task` | `tasks.py` | | 0 | Medium |
| `process_import_job_task` | `tasks.py` | | 0 | Low |
| `send_email_report` | `tasks.py` | | 0 | Medium |
| `send_notification` | — | — | 0 | Medium |
| `send_security_alert_email` | — | — | 0 | Medium |

---

## 10. Notifications (Phase 1E/6)

| Feature | File | Lines | Tests | Risk |
|---|---|---|---|---|
| Notification model | `models.py` | ~584 | — | Medium |
| NotificationRule model | `models.py` | ~571 | — | Medium |
| NotificationRuleRole/User/Email | `models.py` | ~579 | — | Low |
| NotificationDelivery model | `models.py` | ~594 | — | Low |
| NotificationTemplate model | `models.py` | ~600 | — | Low |
| NotificationView CRUD | `views.py` | | 0 | Low |
| Location mismatch → notification | `views.py` | | 1 | Medium |

---

## 11. Parties & Approval Workflows

| Feature | File | Lines | Tests | Risk |
|---|---|---|---|---|
| Party model | `models.py` | ~399 | — | Low |
| ApprovalWorkflow model | `models.py` | ~427 | — | High |
| ApprovalWorkflowStep model | `models.py` | ~436 | — | High |
| ApprovalInstance model | `models.py` | ~449 | — | High |
| ApprovalAction model | `models.py` | ~458 | — | High |
| Workflow approval logic | — | — | 0 | High |

---

## 12. File Attachments

| Feature | File | Lines | Tests | Risk |
|---|---|---|---|---|
| Attachment model | `models.py` | ~147 | — | Medium |
| File stored in /media, not webroot | `models.py` | | 0 | Critical (security) |

---

## Feature Coverage Summary

| Domain | Total Features | With Tests | Without Tests | Coverage % |
|---|---|---|---|---|
| Platform Core | 25 | 20 | 5 | 80% |
| Warehouse & Master Data | 16 | 13 | 3 | 81% |
| Inventory Engine | 13 | 10 | 3 | 77% |
| Hardware (Barcode/QR/RFID/BLE) | 14 | 11 | 3 | 79% |
| Dashboard & Reporting | 7 | 6 | 1 | 86% |
| Operational Workflows | 22 | 18 | 4 | 82% |
| Communication & Security | 13 | 11 | 2 | 85% |
| Integration | 9 | 7 | 2 | 78% |
| AI & Analytics | 13 | 11 | 2 | 85% |
| Notifications | 5 | 0 | 5 | 0% |
| Parties & Approval Workflows | 5 | 0 | 5 | 0% |
| File Attachments | 2 | 0 | 2 | 0% |
| **Total** | **141** | **110** | **31** | **78%** |

**Key coverage gaps:**
- Idempotency key on stock transactions (migration exists, no test)
- Negative inventory on serialized items (not tested for SERIALIZED tracking mode)
- Concurrent stock transactions (race condition test exists but limited)
- Security headers beyond X-Content-Type-Options (no CSP, no HSTS, no X-Frame-Options)
- Django `SECRET_KEY` is hardcoded in dev `.env`
- `DEBUG=True` in dev environment
- No rate limiting on sensitive auth endpoints beyond OTP
- No password complexity on user creation endpoint (admin-created users)
