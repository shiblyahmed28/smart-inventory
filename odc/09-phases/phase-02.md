# Phase 2 — Operational Workflow & Warehouse Control

## Objective
Implement requisitions, multi-level approvals, reservations in workflow, transfers, returns, physical audit, putaway and reorder notifications.

## In scope
- requisition
- multi-level approval
- ANY_ONE/ALL_REQUIRED/MINIMUM_N_OF_M
- self approval config
- partial issue
- warehouse transfer
- in-transit
- stock return workflow
- physical audit and approval
- putaway rules
- reorder alerts/notifications

## Out of scope
- Unlisted future-phase features.
- Unnecessary framework rewrites or unrelated refactors.

## Acceptance criteria
- approved requisitions reserve stock
- partial issue works
- transfer state changes are consistent
- audit creates authorized adjustment
- putaway recommendations are logged
- reorder notification fires only when threshold is crossed/active

## Required engineering behavior
- Preserve earlier accepted behavior.
- Add regression tests for changes affecting earlier phases.
- Update documentation and phase status.
- Do not claim completion until all acceptance criteria are verified.