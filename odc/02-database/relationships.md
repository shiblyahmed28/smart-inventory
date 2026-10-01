# Key Relationships

```text
Organization
  ├─ Users via memberships
  ├─ Warehouses
  │    └─ Locations (self-hierarchy)
  ├─ Categories
  │    └─ Item Types
  │         └─ Items
  │              └─ Lots
  │                   └─ Inventory Units
  │                        └─ Parent Inventory Unit
  │              └─ Identifiers
  └─ Roles
       ├─ Permissions
       └─ Warehouse Scopes

Inventory Transaction
  ├─ Transaction Lines
  └─ Inventory Movements
          └─ Inventory Balance projection

Requisition
  ├─ Requisition Lines
  │     └─ Reservations
  └─ Approval Instance
       └─ Approval Actions

Stock Transfer
  └─ Transfer Lines
       └─ In Transit records

Stock Audit
  ├─ Assignments
  └─ Audit Lines
       └─ Approved adjustment transaction
```
