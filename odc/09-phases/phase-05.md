# Phase 5 — Integration & Automation

## Objective
Expand external integration, imports, advanced search and automated monthly reporting.

## In scope
- external REST item/master API
- external mapping
- import jobs
- CSV/Excel
- webhook foundation
- scheduled polling foundation
- advanced search
- automated monthly report generation/email

## Out of scope
- Unlisted future-phase features.
- Unnecessary framework rewrites or unrelated refactors.

## Acceptance criteria
- external item data maps safely
- invalid imports are traceable
- search respects scope
- scheduled reports are reproducible and idempotent

## Required engineering behavior
- Preserve earlier accepted behavior.
- Add regression tests for changes affecting earlier phases.
- Update documentation and phase status.
- Do not claim completion until all acceptance criteria are verified.