# System Architecture

The system is a modular monolith.

```text
React + TypeScript
        |
        | REST / JSON
        v
Django + DRF
  | Platform Core
  | Inventory Domain
  | Workflow Domain
  | Reporting
  | Integration/Hardware adapters
        |
        +---- PostgreSQL
        +---- Redis
        +---- Celery
```

## Data flow
1. React requests an API.
2. Django authenticates the actor.
3. Django evaluates effective permissions and organization/warehouse scope.
4. Domain/service code validates the business operation.
5. Database transaction applies the change.
6. Audit/domain event is recorded.
7. Notifications/background jobs are queued as needed.
8. Read models/balances/dashboard queries reflect the committed state.

## Deployment
Phase 0/1 development uses Docker Compose on the desktop. Production is later deployed to a VM using Docker Compose with persistent PostgreSQL, Redis and file-storage volumes.

## Architecture boundaries
- `platform` modules must not depend on inventory-specific business rules.
- Inventory services may use platform services such as audit, notifications and authorization.
- Hardware adapters may create normalized events but may not directly bypass inventory services.
