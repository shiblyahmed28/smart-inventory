# Phase 1E — Dashboard & Reporting

## Objective
Deliver scoped dashboards, reports, exports and month-end snapshots.

## In scope
- dashboard engine
- KPI cards
- graphs
- date/warehouse filters
- saved dashboard preferences
- report definitions
- role report access
- column selection
- PDF/XLSX/CSV
- saved reports
- report execution
- monthly immutable snapshots
- email report foundation

## Out of scope
- Unlisted future-phase features.
- Unnecessary framework rewrites or unrelated refactors.

## Acceptance criteria
- dashboard respects warehouse scope
- combined warehouse reports work
- selected columns affect web/PDF
- XLSX/CSV exports match web results
- monthly snapshot is immutable after finalize
- report execution is audited
- unauthorized report data cannot be retrieved

## Required engineering behavior
- Preserve earlier accepted behavior.
- Add regression tests for changes affecting earlier phases.
- Update documentation and phase status.
- Do not claim completion until all acceptance criteria are verified.