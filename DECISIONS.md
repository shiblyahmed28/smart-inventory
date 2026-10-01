# Architecture Decision Log

## ADR-001 — Modular monolith
The initial implementation is a modular monolith using Django + DRF. Future extraction into services is allowed only when justified by scale or operational need.

## ADR-002 — Platform Core + Business Domains
Reusable capabilities such as users, RBAC, sessions, audit, notifications, settings, localization, theme and attachments are treated as platform capabilities. Inventory-specific behavior remains in inventory domain modules.

## ADR-003 — Organization-ready from day one
Phase 1 uses one organization, but major tenant-owned records carry organization scope so multi-organization support can be introduced later.

## ADR-004 — Inventory ledger is authoritative history
Posted inventory movements are immutable. Current balances are a derived/maintained operational projection used for fast queries.

## ADR-005 — No negative inventory by default
The system rejects stock issues that would result in negative available stock. Any future override must be explicit, audited and configuration-driven.

## ADR-006 — Reservation on requisition approval
Approved requisitions reserve stock. Physical issue reduces on-hand stock and consumes reservation.

## ADR-007 — Identification abstraction
Barcode, QR, RFID, BLE and future methods are represented by a common inventory-identifier model plus hardware events. The inventory engine remains independent of a specific technology.

## ADR-008 — Official location vs detected location
Official inventory location is maintained separately from the last location detected by RFID/BLE. A mismatch can trigger alerts and investigation.

## ADR-009 — Dynamic location hierarchy
Warehouse subdivisions use a self-referencing location tree rather than fixed Zone/Shed/Rack/Shelf tables.

## ADR-010 — Tracking modes
Items support BULK, LOT and SERIALIZED tracking. Serialized units have quantity 1. Parent/child inventory units are optional and support nested packing structures.

## ADR-011 — Configurable valuation
An organization selects the inventory valuation method before operational transactions are relied upon. Changing valuation after transactions exist requires controlled administrative migration, not a casual setting change.

## ADR-012 — Immutable monthly snapshots
Month-end stock snapshots are stored as immutable historical data after finalization.

## ADR-013 — Server-side authorization
The backend enforces permission and warehouse scope. React only hides/filters UX elements.

## ADR-014 — Master Settings are categorized
Global/default settings use typed configuration records. Complex business rules such as approval workflows, putaway rules and notification rules use dedicated relational structures.

## ADR-015 — Phase-gated delivery
Development proceeds in accepted phases. A later phase may extend earlier modules but must preserve accepted behavior and add regression tests.
