# Consolidated Requirements

## Core platform
- React + TypeScript frontend.
- Django + DRF backend.
- PostgreSQL database.
- Redis + Celery.
- Docker Compose.
- Desktop-first development; VM deployment after tuning.
- Modular monolith.
- One organization in Phase 1; organization-ready data model from day one.

## Users and security
- Super Admin.
- Configurable Admin.
- Users can be active/deactivated.
- Username unique; email unique; either can authenticate.
- Multiple roles per user.
- Multiple roles in same warehouse are allowed.
- Different roles in different warehouses are allowed.
- Roles contain system-defined permissions selected by administrators.
- Roles can access configured dashboards and reports.
- Login history includes IP, time, device type, user agent/browser/OS and approximate location.
- User can view own login history; authorized admin can view all users' history.
- Force logout, force logout all other sessions.
- Profile page.
- Forgot/reset password by email.
- Admin may reset a user's password but must never read an existing password.

## Warehouse
- Multiple warehouses.
- Warehouse = Store.
- Warehouse has code, bilingual name, contact/location details and active status.
- Warehouse personnel are derived from role assignments, not duplicate in-charge/approver fields.
- Location hierarchy is optional and dynamic: Zone/Shed/Section/Rack/Shelf/Bin/etc.
- Locations support capacity and status.

## Item master
- Category -> Item Type -> Item/SKU -> Lot -> Inventory Unit.
- Categories can be hierarchical.
- Brand/manufacturer/supplier are optional.
- SKU is system generated.
- OID is system generated.
- Items support custom fields.
- Items support BULK, LOT, SERIALIZED tracking.
- Optional batch/lot and expiry data.
- UOM and item-specific conversions.
- Optional parent/sub-ID hierarchy; parent may contain different item types.
- Serialized unit quantity is 1.

## Inventory
- Opening stock.
- Manual stock in/out.
- Stock return.
- Stock adjustment.
- Lot-based valuation.
- Configurable valuation method: FIFO, Weighted Average, Specific Identification.
- No negative stock by default.
- On Hand / Reserved / Available.
- Approved requisitions reserve inventory.
- Atomic inventory transactions and immutable ledger.
- Stock transfer supports IN_TRANSIT state.
- Physical audit with auditor assignment, expected/count/variance, evidence and approval.
- Reorder policy per Item + Warehouse.

## Identification
- Barcode optional/configurable.
- QR optional/configurable.
- RFID optional/configurable.
- Bluetooth/BLE optional/configurable.
- Additional identification methods can be configured later.
- Barcode/QR generation and printable labels.
- Keyboard-wedge scanners supported.
- Camera scanning supported as an alternative.
- Multiple identifiers may be attached to one item/unit, while the internal generated identifier remains authoritative.

## Putaway
- Configurable rules with priority.
- System recommends target location.
- Authorized user may override.
- Store rule, suggested location, actual location, reason and actor.
- Capacity can be considered.

## Dashboard
- One reusable dashboard engine, filtered by effective user scope.
- KPIs: stock value, stock quantity, item types, warehouses, reorder/critical items, pending requisitions/transfers.
- Graphs: stock by warehouse/category, monthly transactions, top/most demanded items.
- Date and warehouse filters.
- Saved dashboard preferences.

## Reporting
- Current stock.
- Stock by warehouse/location/category.
- Valuation.
- Stock in/out/return.
- Inventory movement.
- Item ledger.
- Opening stock.
- Requisitions/transfers/audits when available.
- Role-based report access.
- Warehouse-scoped output.
- Combined or separate warehouse view.
- Column selection.
- PDF/XLSX/CSV.
- Saved filters.
- Monthly immutable snapshots.
- Email report from selected users/recipients.

## Notifications
- Configurable by event, role, warehouse and selected users/emails.
- In-app and email initially; SMS later.
- Event examples: low/reorder stock, requisition state changes, transfer state changes, audit events, location mismatch.

## Settings
Admin-only Master Settings with categorized configuration for general system, organization, inventory, valuation, approval, barcode/QR, RFID, BLE, reorder, notifications, email, reporting, localization, theme and security.

## Integrations
- Initial REST API for item/master-data integration only.
- Future webhooks, scheduled polling, CSV/Excel and broader integrations.

## Future features
- Advanced search.
- Automatic monthly reports.
- Gate pass.
- OTP login.
- SMS.
- AI/ML inventory intelligence.
- More hardware/IoT integrations.
- Multi-organization operation.
