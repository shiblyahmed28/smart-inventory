# AI-18 Verification and Fix Prompt

You are the active verification-and-fix agent for CURRENT Smart Inventory AI phase AI-18.

Read root `AGENTS.md`, `AI-AGENTS.md`, the AI-18 phase document, the implementation prompt just executed,
and the relevant architecture/security/data documents.

Your job is NOT a passive code review. Execute verification end-to-end and FIX/DEVELOP missing functionality in the current phase.

## Required process
1. Inspect implementation and migrations/configuration.
2. Run backend/unit/API tests.
3. Run frontend/unit/component tests.
4. Run integration/workflow/end-to-end tests for the phase.
5. Exercise authorization boundaries, especially organization and warehouse scope.
6. Exercise empty data, invalid input, timeout/outage and dependency-failure paths where applicable.
7. Exercise Docker Compose build/start/migration/health behavior relevant to the phase.
8. Exercise security cases relevant to AI, including prompt injection and tool abuse where applicable.
9. Check regression of earlier inventory and AI phases.
10. For every defect or unmet criterion: reproduce → diagnose → FIX/DEVELOP in AI-18 only → retest.
11. Repeat until all acceptance criteria pass.

## Phase-specific verification focus
Optionally extract stable AI components into reusable internal packages/modules. Preserve application behavior and APIs. Add package-level tests, compatibility rules, migration guidance and a rollback plan. Do not destabilize or rewrite the core application.

## PASS requirement
Report PASS only when the AI-18 acceptance criteria are satisfied with concrete test evidence and no known blocking defect remains.
If anything fails, keep fixing and retesting. Do not move to AI-19.
