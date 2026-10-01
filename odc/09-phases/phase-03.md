# Phase 3 — RFID

## Objective
Integrate UHF RFID for zone-level detection using normalized hardware events.

## In scope
- hardware devices/readers
- RFID identifier mapping
- reader location mapping
- event ingestion
- zone detection
- last detected location
- mismatch detection
- diagnostic history

## Out of scope
- Unlisted future-phase features.
- Unnecessary framework rewrites or unrelated refactors.

## Acceptance criteria
- reader events resolve tags
- last detected location updates
- official location remains authoritative
- location mismatch can be reported/alerted
- RFID is optional and inventory works without it

## Required engineering behavior
- Preserve earlier accepted behavior.
- Add regression tests for changes affecting earlier phases.
- Update documentation and phase status.
- Do not claim completion until all acceptance criteria are verified.