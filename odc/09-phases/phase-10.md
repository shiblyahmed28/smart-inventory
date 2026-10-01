# Phase 10 — Multi-Organization

## Objective
Enable multiple organizations with strict tenant isolation.

## In scope
- organization management
- tenant-aware RBAC
- tenant-aware settings
- tenant-aware reports
- data isolation tests

## Out of scope
- Unlisted future-phase features.
- Unnecessary framework rewrites or unrelated refactors.

## Acceptance criteria
- no cross-organization reads/writes
- admin context is explicit
- background jobs carry organization scope

## Required engineering behavior
- Preserve earlier accepted behavior.
- Add regression tests for changes affecting earlier phases.
- Update documentation and phase status.
- Do not claim completion until all acceptance criteria are verified.