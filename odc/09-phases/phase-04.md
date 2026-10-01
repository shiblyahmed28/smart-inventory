# Phase 4 — Bluetooth / BLE

## Objective
Optionally add BLE identification and zone detection without coupling it to inventory correctness.

## In scope
- BLE device/gateway adapter
- beacon identifier
- event normalization
- zone detection
- signal/confidence
- last detected location

## Out of scope
- Unlisted future-phase features.
- Unnecessary framework rewrites or unrelated refactors.

## Acceptance criteria
- BLE path is optional
- events are normalized
- detection metadata is retained
- inventory remains usable without BLE

## Required engineering behavior
- Preserve earlier accepted behavior.
- Add regression tests for changes affecting earlier phases.
- Update documentation and phase status.
- Do not claim completion until all acceptance criteria are verified.