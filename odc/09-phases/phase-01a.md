# Phase 1A — Platform Core

## Objective
Implement reusable users, authentication, sessions, RBAC, audit, settings, localization, themes, email and notification foundation.

## In scope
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

## Out of scope
- Unlisted future-phase features.
- Unnecessary framework rewrites or unrelated refactors.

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

## Required engineering behavior
- Preserve earlier accepted behavior.
- Add regression tests for changes affecting earlier phases.
- Update documentation and phase status.
- Do not claim completion until all acceptance criteria are verified.

## Special implementation notes
- The warehouse-scope relation may be structurally referenced before concrete warehouse records exist; actual role-to-warehouse scope management becomes operational in Phase 1B.
- Super Admin must not be accidentally locked out by configurable role changes.
- Password hashes and SMTP secrets must never be readable in UI/API responses.
