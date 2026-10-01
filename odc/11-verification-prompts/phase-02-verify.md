# Phase 02 — Verification and Fix Prompt

Read `AGENTS.md`, `DECISIONS.md`, `odc/09-phases/phase-02.md`, and all architecture documents referenced by that phase.

You are performing a **verification-and-fix pass**, not a documentation-only review. Audit the actual repository, run the code, inspect database migrations, inspect API behavior, inspect frontend behavior, and inspect Docker services.

## Mandatory behavior
If any criterion below is missing, broken, insecure, incorrectly implemented, only mocked when a real implementation is required for this phase, or inconsistent with the architecture:

**Develop or fix it now. Do not merely report the problem.**

Do not implement unrelated future-phase features. Preserve all previously accepted behavior.

## Phase checklist
- [ ] Requisitions with multiple lines
- [ ] Multi-level approval workflow
- [ ] ANY_ONE/ALL_REQUIRED/MINIMUM_N_OF_M
- [ ] Self-approval configuration
- [ ] Reservation on approval
- [ ] Partial issue
- [ ] Cancellation/rejection
- [ ] Warehouse transfer approval
- [ ] IN_TRANSIT
- [ ] Partial receipt/discrepancy
- [ ] Stock return workflow
- [ ] Physical audit assignments
- [ ] Audit variance and approval
- [ ] Putaway rules and priority
- [ ] Capacity checks
- [ ] Reorder alerts
- [ ] Notification routing

## Required security tests
- Attempt unauthorized API calls directly.
- Attempt to access another warehouse by changing request parameters.
- Attempt to bypass frontend restrictions through API calls.
- Verify organization scope where applicable.
- Verify sensitive data/secrets are not returned.

## Required engineering tests
- Run focused tests for this phase.
- Run the complete regression suite.
- Run Docker build/start validation.
- Verify migrations are consistent.
- Add regression tests for each defect fixed.

## Required output
Return a matrix:

`Criterion | PASS/FAIL | Evidence | Fix applied`

Then report:
1. Root causes discovered.
2. Files changed.
3. Database/migration changes.
4. Tests added.
5. Focused test result.
6. Full regression result.
7. Docker validation result.
8. Remaining limitations.
9. Final acceptance status.

Only declare `PHASE 02 ACCEPTED` when every in-scope criterion passes. Do not automatically start the next phase.
