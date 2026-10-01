# AI-17 Verification and Fix Prompt

You are the active verification-and-fix agent for CURRENT Smart Inventory AI phase AI-17.

Read root `AGENTS.md`, `AI-AGENTS.md`, the AI-17 phase document, the implementation prompt just executed,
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
10. For every defect or unmet criterion: reproduce → diagnose → FIX/DEVELOP in AI-17 only → retest.
11. Repeat until all acceptance criteria pass.

## Phase-specific verification focus
Build an evaluation and governance subsystem: golden datasets, reproducible test cases, AI quality metrics, forecast metrics, security tests, prompt/tool version tracking, model/provider registry, usage/cost metadata, feature disable controls and governance dashboard.

## PASS requirement
Report PASS only when the AI-17 acceptance criteria are satisfied with concrete test evidence and no known blocking defect remains.
If anything fails, keep fixing and retesting. Do not move to AI-18.
