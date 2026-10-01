# Phase 01a — Verification and Fix Prompt

Read `AGENTS.md`, `DECISIONS.md`, `odc/09-phases/phase-01a.md`, and all architecture documents referenced by that phase.

You are performing a **verification-and-fix pass**, not a documentation-only review. Audit the actual repository, run the code, inspect database migrations, inspect API behavior, inspect frontend behavior, and inspect Docker services.

## Mandatory behavior
If any criterion below is missing, broken, insecure, incorrectly implemented, only mocked when a real implementation is required for this phase, or inconsistent with the architecture:

**Develop or fix it now. Do not merely report the problem.**

Do not implement unrelated future-phase features. Preserve all previously accepted behavior.

## Phase checklist
- [ ] Username and email login
- [ ] Logout
- [ ] Forgot-password/reset foundation
- [ ] Session registry and login history
- [ ] Force logout
- [ ] Users and profiles
- [ ] User deactivation
- [ ] Super Admin/Admin
- [ ] Roles and system permissions
- [ ] Custom roles
- [ ] Multiple role assignments
- [ ] Audit log
- [ ] Master Settings
- [ ] Email configuration
- [ ] English/Bangla foundation
- [ ] Themes and user preferences
- [ ] Attachment foundation
- [ ] Server-side authentication/authorization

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

Only declare `PHASE 01a ACCEPTED` when every in-scope criterion passes. Do not automatically start the next phase.
