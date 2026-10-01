# Phase 6 — Communication & Security Expansion

## Objective
Add OTP, SMS, gate pass and advanced communication/security controls.

## In scope
- email OTP
- mobile OTP
- SMS
- advanced notification templates
- gate pass
- security policies
- session hardening

## Out of scope
- Unlisted future-phase features.
- Unnecessary framework rewrites or unrelated refactors.

## Acceptance criteria
- OTP flows are secure and rate-limited
- SMS provider is abstracted
- gate pass references stock movement
- security controls are audited

## Required engineering behavior
- Preserve earlier accepted behavior.
- Add regression tests for changes affecting earlier phases.
- Update documentation and phase status.
- Do not claim completion until all acceptance criteria are verified.