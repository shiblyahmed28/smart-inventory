# Phase 11 — Reusable Platform Extraction

## Objective
Package reusable platform capabilities for future solutions.

## In scope
- platform-core package/module boundary
- reusable auth
- RBAC
- session/login history
- audit
- notifications
- settings
- theme
- localization
- attachments

## Out of scope
- Unlisted future-phase features.
- Unnecessary framework rewrites or unrelated refactors.

## Acceptance criteria
- inventory app depends on platform-core cleanly
- a sample second application can reuse core capabilities

## Required engineering behavior
- Preserve earlier accepted behavior.
- Add regression tests for changes affecting earlier phases.
- Update documentation and phase status.
- Do not claim completion until all acceptance criteria are verified.