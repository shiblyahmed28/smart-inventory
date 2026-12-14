# Smart Inventory Platform — Agent Instructions

## Purpose
This repository implements the Smart Inventory & Warehouse Management Platform described in `/odc`.

## Required reading before changes
Always read:
1. `AGENTS.md`
2. `DECISIONS.md`
3. the relevant documents under `/odc`
4. the current phase specification before implementation

## Architecture rules
- Use a modular monolith unless an architecture document explicitly authorizes an extraction.
- Frontend: React + TypeScript.
- Backend: Django + Django REST Framework.
- Database: PostgreSQL.
- Async/background: Celery + Redis.
- Deployment: Docker Compose.
- Keep platform-core capabilities reusable from inventory-domain capabilities.
- Do not introduce Kubernetes, Kafka, or microservices for ordinary feature work.

## Inventory invariants
- Inventory is ledger-driven.
- Posted inventory movements are immutable.
- Corrective actions use compensating transactions.
- Negative inventory is prohibited by default.
- `available = on_hand - reserved`.
- `reserved <= on_hand`.
- Serialized inventory unit quantity is 1.
- Stock transactions are atomic.
- Duplicate writes must be protected by idempotent references/checks.
- Opening stock is a real inventory transaction.
- Requisition approval reserves stock; physical issue consumes the reservation.

## Authorization invariants
- React visibility is not security.
- Django must enforce authentication, permission, organization scope, and warehouse scope.
- Do not create module-specific authorization systems.
- Role permissions and warehouse scopes are separate concepts.
- Users can have multiple roles and warehouse-scoped assignments.

## Hardware invariants
- Barcode, QR, RFID and BLE are optional identification/location technologies.
- The inventory engine must work without hardware.
- Hardware integrations use adapters/events.
- Never couple the inventory domain to one vendor SDK.
- Official location and last detected hardware location are separate.

## Data safety
- Never store plaintext passwords.
- Never expose secrets through normal API responses.
- Deactivate users/master data instead of destructive deletion where historical records exist.
- Do not delete posted inventory, approval, audit, or monthly snapshot history.
- Use Django migrations for schema evolution.

## Development workflow
For each phase:
1. Read architecture.
2. Inspect existing code.
3. Identify impacted models/APIs/UI.
4. Implement only the current phase.
5. Run focused tests.
6. Run full regression tests.
7. Update documentation.
8. Report PASS/FAIL against acceptance criteria.
9. Do not start the next phase automatically.

## Future-phase discipline
Preserve extension points, but do not implement future-phase features merely because they are described elsewhere.

## Testing
Every significant feature must have automated tests for:
- happy path
- validation failures
- authorization failures
- warehouse scope failures
- duplicate/retry behavior
- transaction integrity
- regression

## Completion reporting
Never say a phase is complete unless its acceptance criteria have been verified against the actual repository and tests.

## Commands
- Backend tests: `cd backend && python manage.py test app.tests_<phase> --keepdb --verbosity=2`
- Frontend tests: `cd frontend && npx vitest run`
- Typecheck: `cd frontend && npx tsc --noEmit` (if tsconfig exists)
