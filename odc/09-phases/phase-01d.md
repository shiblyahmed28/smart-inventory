# Phase 1D — Barcode & QR

## Objective
Add operational barcode/QR generation and physical scanning paths on top of the inventory engine.

## In scope
- Code 128
- QR
- label generation
- single/batch generation
- keyboard-wedge scanner
- camera scanner
- mass stock-in
- mass stock-out
- duplicate/not-found handling

## Out of scope
- Unlisted future-phase features.
- Unnecessary framework rewrites or unrelated refactors.

## Acceptance criteria
- cheap keyboard-emulation scanner works
- camera scan works
- labels contain configured fields
- scanning resolves identifiers
- mass scan pre-validation works
- confirmed batch creates one controlled inventory operation
- duplicate scans are handled explicitly

## Required engineering behavior
- Preserve earlier accepted behavior.
- Add regression tests for changes affecting earlier phases.
- Update documentation and phase status.
- Do not claim completion until all acceptance criteria are verified.