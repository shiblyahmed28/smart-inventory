# Phase 1C — Core Inventory Engine

## Objective
Implement the authoritative inventory transaction, ledger and balance engine.

## In scope
- lots
- inventory units
- parent/child units
- identifiers foundation
- opening stock
- stock in
- direct stock out
- stock return
- adjustment foundation
- inventory transaction/lines
- immutable movements
- balances
- UOM conversion
- valuation
- status/condition
- reorder policy foundation
- reservation foundation

## Out of scope
- Unlisted future-phase features.
- Unnecessary framework rewrites or unrelated refactors.

## Acceptance criteria
- stock in/out changes ledger and balance atomically
- no negative available stock
- opening stock is a transaction
- lot costs are retained
- serialized unit quantity=1
- parent/child identity works
- barcode identifier can attach but barcode scanning UI is Phase 1D
- reservation calculations obey invariants
- rollback tests pass

## Required engineering behavior
- Preserve earlier accepted behavior.
- Add regression tests for changes affecting earlier phases.
- Update documentation and phase status.
- Do not claim completion until all acceptance criteria are verified.

## Special implementation notes
- The ledger is authoritative history; balance is the current projection.
- Implement transaction atomicity and concurrency-safe reservation/issue where applicable.
- Do not implement barcode scanning UI here; Phase 1D consumes the identifier model.
