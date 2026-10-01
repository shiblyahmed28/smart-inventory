# Phase Matrix

| Phase | Primary deliverable | Prerequisite | Main acceptance signal |
|---|---|---|---|
| 0 | Technical foundation | None | Clean Docker start + test scaffold |
| 1A | Platform core | 0 | Secure users/RBAC/session/audit/settings |
| 1B | Warehouse + master | 1A | Multi-warehouse and item hierarchy work |
| 1C | Inventory engine | 1B | Ledger/balance/invariants work |
| 1D | Barcode/QR | 1C | Physical scanner workflow works |
| 1E | Dashboard/reports | 1D | Scoped analytics and export work |
| 2 | Operational workflows | Phase 1 release | Requisition/transfer/audit/reorder work |
| 3 | RFID | 2 | Zone detection updates normalized events |
| 4 | BLE | 2 | Optional BLE detection path works |
| 5 | Integration/automation | 1E + 2 | External master-data and scheduled jobs work |
| 6 | Communications/security | 2 | OTP/SMS/gate-pass controls work |
| 7 | Advanced WMS | 2 | Warehouse task operations work |
| 8 | AI | Stable inventory/reporting | AI reads structured data safely |
| 9 | Production hardening | Feature complete candidate | Security/performance/recovery acceptance |
| 10 | Multi-org | 9 | Tenant isolation works |
| 11 | Platform extraction | 10 | Reusable core package/app works |
| 12 | Advanced IoT | 11 | Additional hardware adapters work |
