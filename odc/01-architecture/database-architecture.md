# Database Architecture

PostgreSQL is the authoritative operational database.

## Major domains
- Organization and access control
- User/session/security
- Warehouse/location
- Item/master data
- Inventory ledger/balances
- Workflow/approval
- Hardware events
- Reporting/snapshots
- Notifications/settings

## Key invariants
- UUID PKs.
- Organization scope on tenant-owned records.
- Immutable posted movement history.
- Current balance is an operational projection, not the audit history.
- Foreign keys are explicit.
- Master data deactivation preserves historical references.

The detailed table specification is in `odc/02-database/schema.md`.
