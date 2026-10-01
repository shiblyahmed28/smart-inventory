# Codex Execution Prompt — Phase 1C — Core Inventory Engine

You are implementing **Phase 1C — Core Inventory Engine** in the Smart Inventory Platform.

## Read before changing code
1. `AGENTS.md`
2. `DECISIONS.md`
3. `odc/00-project/vision.md`
4. `odc/00-project/requirements.md`
5. `odc/00-project/glossary.md`
6. `odc/00-project/roadmap.md`
7. `odc/00-project/definition-of-done.md`
8. `odc/09-phases/phase-01c.md`
9. Relevant documents under `odc/01-architecture/`, `odc/02-database/`, `odc/03-backend/`, `odc/04-frontend/`, `odc/05-hardware/`, `odc/06-rbac/`, `odc/07-reporting/`, and `odc/08-settings/`.

## Phase objective
Implement the authoritative inventory transaction, ledger and balance engine.

## Scope
- lots
- inventory units
- parent/child units
- identifiers foundation
- opening stock
- stock in
- direct stock out
- stock return
- adjustment foundation
- inventory transaction/lines
- immutable movements
- balances
- UOM conversion
- valuation
- status/condition
- reorder policy foundation
- reservation foundation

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
- stock in/out changes ledger and balance atomically
- no negative available stock
- opening stock is a transaction
- lot costs are retained
- serialized unit quantity=1
- parent/child identity works
- barcode identifier can attach but barcode scanning UI is Phase 1D
- reservation calculations obey invariants
- rollback tests pass

## Completion rule
If any acceptance criterion is not met, report the exact failure and leave the repository in the safest consistent state rather than pretending the phase is complete.
