# Codex Execution Prompt — Phase 1A — Platform Core

You are implementing **Phase 1A — Platform Core** in the Smart Inventory Platform.

## Read before changing code
1. `AGENTS.md`
2. `DECISIONS.md`
3. `odc/00-project/vision.md`
4. `odc/00-project/requirements.md`
5. `odc/00-project/glossary.md`
6. `odc/00-project/roadmap.md`
7. `odc/00-project/definition-of-done.md`
8. `odc/09-phases/phase-01a.md`
9. Relevant documents under `odc/01-architecture/`, `odc/02-database/`, `odc/03-backend/`, `odc/04-frontend/`, `odc/05-hardware/`, `odc/06-rbac/`, `odc/07-reporting/`, and `odc/08-settings/`.

## Phase objective
Implement reusable users, authentication, sessions, RBAC, audit, settings, localization, themes, email and notification foundation.

## Scope
- organization and membership
- users and profiles
- login/logout
- forgot password
- session/login history
- force logout
- permissions
- roles
- multi-role assignment
- warehouse-scope abstraction
- audit log
- master settings
- email configuration
- English/Bangla
- themes and preferences
- notification foundation

## Required workflow
1. Inspect the current repository before editing.
2. Confirm prerequisite phases are accepted in documentation/state.
3. Identify affected modules, models, APIs and UI flows.
4. Reuse existing platform/domain services; do not duplicate them.
5. Implement migrations first when schema changes are required.
6. Implement backend service/domain logic and API contracts.
7. Implement frontend flows against the API.
8. Add unit, API, permission/scope, integration and regression tests appropriate to this phase.
9. Run clean-database and current-database migration checks when applicable.
10. Run the full regression suite.
11. Update phase documentation, changelog and decision log only when decisions changed.
12. Report files changed, migrations, APIs, tests, manual checks, limitations and acceptance status.

## Hard constraints
- Do not implement unlisted future-phase features.
- Do not weaken server-side authorization.
- Do not create a second inventory ledger.
- Do not hard-delete posted inventory history.
- Do not store plaintext passwords/secrets.
- Do not expose unauthorized warehouse or organization data.
- Do not add infrastructure such as microservices/Kafka/Kubernetes unless explicitly approved in a decision record.

## Acceptance criteria
- login by username/email works
- password reset by email works
- admin can manage users and roles
- multi-role assignments work
- server-side permission checks work
- session history and force logout work
- theme/language persist
- audit events are recorded
- email test configuration is protected

## Completion rule
If any acceptance criterion is not met, report the exact failure and leave the repository in the safest consistent state rather than pretending the phase is complete.
