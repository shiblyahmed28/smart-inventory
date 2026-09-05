# ADR-0002 — Append-only stock ledger with a derived `StockLevel` cache

## Context

Phase 2 introduces `StockMovement`/`StockMovementLine` (the transactional
record of every stock change) and `StockLevel` (current on-hand quantity and
value per item/location/lot). Every inventory system faces the same
question: is the "current stock" number a field that gets updated in place,
or a value computed from history?

This ADR is written in Phase 0 — before either model exists — because the
decision shapes the append-only rule in CLAUDE.md §7 that later phases must
not weaken, and because reversing it after Phase 2 ships would mean
rewriting the single entry point (`post_movement`) that every future phase
depends on.

## Decision

`StockMovement` and `StockMovementLine` are append-only: no `save()` after
creation, no update view, no delete permission — not even for superusers.
Corrections are posted as a new movement with `reversal_of` set to the
original, never as an edit.

`StockLevel` is a derived cache, maintained inside the same transaction as
the movement that changes it, and is fully reconstructible from the ledger
via `manage.py rebuild_stock_levels`.

All stock changes go through one function, `apps.stock.services.post_movement`.
No view, admin action, import script, or management command writes stock
directly.

## Consequences

- An auditor asking "what actually happened, and what did we believe at the
  time" gets both answers from the ledger — a wrong entry followed by its
  reversal shows the mistake and the correction, rather than erasing the
  mistake.
- `StockLevel` can never drift from the ledger without it being a *bug*
  rather than an *inherent risk* — `rebuild_stock_levels --check` gives a
  concrete, automatable way to detect and recover from that drift.
- Every future feature that touches stock (requisitions, transfers,
  cycle counts, RFID observations) must funnel through `post_movement`
  rather than inventing its own write path. This is a constraint on all of
  Phases 2–12, not just Phase 2.
- Storage cost is higher than a mutate-in-place design (a correction is two
  rows, not one edit), which is accepted deliberately.

## Alternatives rejected

**Mutable stock rows with an audit log on the side.** Rejected because the
audit log and the "real" data can disagree, and reconciling them requires
trusting whichever one a given bug happened not to touch. Append-only makes
the ledger the only place truth can live.

**Soft-deletable/editable movements gated by permission.** Rejected because
"only admins can edit a posted movement" still leaves a window where history
is rewritten rather than corrected — exactly the failure mode append-only is
meant to close.
