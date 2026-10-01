# Domain Glossary

**Organization** — top-level business tenant/context.

**Warehouse / Store** — a physical inventory holding location managed as one operational unit.

**Location** — a node in a warehouse's nested physical hierarchy, such as Zone, Rack, Shelf or Bin.

**Category** — high-level classification of inventory.

**Item Type** — product/type definition under a category.

**Item / SKU** — concrete stockable definition with a unique SKU.

**Lot / Batch** — a stock grouping used for cost/provenance/expiry tracking.

**Inventory Unit** — an individually represented physical handling/serialized unit. Can have quantity 1 and can participate in parent-child structures.

**OID** — system-generated human-readable identity for an inventory unit or other business object where required.

**Sub-ID** — child inventory-unit identity linked to a parent unit such as Box -> 100 devices.

**Identifier** — an external/technical identifier attached to an item or unit, such as Barcode, QR, RFID or BLE.

**On Hand** — physically held quantity represented by current inventory balance.

**Reserved** — on-hand quantity committed to approved demand but not physically issued.

**Available** — on-hand minus reserved, subject to system rules.

**Inventory Movement** — immutable posted stock movement used for historical traceability.

**Inventory Transaction** — business-level header that causes one or more inventory movements.

**Requisition** — a demand request for one or more items.

**Reservation** — temporary commitment created from an approved requisition.

**Transfer** — movement of stock from one warehouse to another.

**Audit** — physical stock verification workflow.

**Putaway** — process of determining and recording where received stock should be stored.

**Reorder Point** — threshold at or below which reorder/low-stock handling is triggered.

**Party / Receiver** — employee, user, department, external person, contractor or other recipient of stock.

**Official Location** — location recorded by the inventory system as the current authoritative location.

**Last Detected Location** — most recent location inferred from hardware detection.

**Platform Core** — reusable authentication, RBAC, sessions, audit, notifications, settings, localization, theme and attachment capabilities.
