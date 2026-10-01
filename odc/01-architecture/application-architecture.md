# Application Architecture

Recommended Django application domains:

```text
organizations
accounts
rbac
sessions
system_settings
audit
notifications
localization
ui_preferences
attachments
warehouses
items
inventory
requisitions
approvals
transfers
audits
putaway
reports
dashboard
hardware
barcode
rfid
bluetooth
integrations
```

The exact app count may be adjusted during Phase 0 if a smaller grouping materially improves maintainability. Do not create dozens of empty apps only for visual symmetry.

## Service pattern
Views -> serializers/validators -> application service -> domain model/query layer -> database.

## Read/write separation
Do not introduce CQRS infrastructure unless needed. Use clear write services and optimized selectors/query modules inside the modular monolith.
