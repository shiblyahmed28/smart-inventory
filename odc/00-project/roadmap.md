# Development Roadmap

## Phase 0 — Engineering Foundation
Repository, Docker, backend/frontend skeleton, database, Redis/Celery, testing, API conventions, logging, configuration and documentation.

## Phase 1A — Platform Core
Organization, users, profiles, authentication, password recovery, sessions, login history, force logout, RBAC, permissions, audit, settings, localization, theme, email and notification foundation.

## Phase 1B — Warehouse and Master Data
Warehouses, dynamic locations, categories, item types, items/SKUs, brands, manufacturers, suppliers, UOM and custom item attributes.

## Phase 1C — Core Inventory Engine
Lots, inventory units, parent/child units, identifiers, opening stock, stock in/out/return/adjustment, ledger, balances, reservations foundation, valuation and reorder policy foundation.

## Phase 1D — Barcode and QR
Barcode/QR generation, labels, keyboard-wedge scanner, camera scanning, mass scan operations.

## Phase 1E — Dashboard and Reporting
Scoped dashboard, reports, export, saved filters, monthly snapshots and report email foundation.

### Phase 1 Release
1A + 1B + 1C + 1D + 1E.

## Phase 2 — Operational Workflow
Requisition, multi-level approval, reservation, partial issue, transfers, in-transit handling, return, physical audit, adjustment approval, putaway rules and reorder notifications.

## Phase 3 — RFID
UHF RFID tags/readers, zone-level detection, normalized hardware events, last-detected location and mismatch detection.

## Phase 4 — Bluetooth / BLE
Optional BLE identification and zone/location detection using a gateway/adapter architecture.

## Phase 5 — Integration and Automation
External REST API expansion, imports, webhooks, scheduled polling, advanced search and automatic monthly report jobs.

## Phase 6 — Communication and Security Expansion
OTP, SMS, advanced email, security controls and gate pass.

## Phase 7 — Advanced Warehouse Operations
Picking, packing, pallets, containers, cycle counting, advanced capacity and task management.

## Phase 8 — AI / Intelligence
Demand forecasting, recommendations, anomaly detection, natural-language search, AI summaries and intelligent reporting.

## Phase 9 — Production Hardening
Security, performance, observability, backup/restore, production Docker and reliability hardening.

## Phase 10 — Multi-Organization Operation
Enable multiple organizations and enforce organization isolation end-to-end.

## Phase 11 — Reusable Platform Extraction
Package Platform Core for reuse in other solutions while retaining clear application-domain boundaries.

## Phase 12 — Advanced Hardware / IoT
Industrial RFID, fixed portals, smart shelves, IoT sensors and additional device integrations.
