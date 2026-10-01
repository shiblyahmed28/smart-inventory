# Codex Working Method

## Before a phase
- Pull/checkout the stable branch.
- Verify previous phase status is ACCEPTED/LOCKED.
- Read all mandatory documents.

## During a phase
- Keep commits focused.
- Update tests with code.
- Do not accumulate undocumented architecture drift.
- If a foundational decision must change, record an ADR before proceeding.

## After a phase
- Run tests.
- Run migration checks.
- Verify the main UI flow.
- Update phase status.
- Tag/release the phase when accepted.

Suggested tags:
- `v0.1.0-phase-0`
- `v0.2.0-phase-1a`
- `v0.3.0-phase-1b`
- ...
