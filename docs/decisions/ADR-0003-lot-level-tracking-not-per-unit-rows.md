# ADR-0003 — Lot-level tracking rather than a row per physical unit

## Context

Phase 10 needs to track batches with different purchase prices, expiry
dates, and free-text notes. The tempting default is "one row per physical
item received," which for high-volume consumables (pens, cable, cement)
means generating hundreds or thousands of rows per receipt.

This ADR is written in Phase 0 because `Item.tracking` (the field that
selects between the two designs below) is foundational to the catalog
(Phase 1) and the stock ledger (Phase 2); choosing it late would mean
migrating years of ledger data.

## Decision

`Item.tracking` selects one of three granularities:

- `NONE` — quantity only (cleaning supplies, loose hardware).
- `LOT` — one `Lot` row per receipt, not per unit (pens, cable, cement).
- `SERIAL` — one `ItemUnit` row per physical object (laptops, meters,
  machinery), for items where each unit is genuinely individually
  identifiable.

A `LOT`-tracked receipt of 1,000 pens creates **one** `Lot` row, not 1,000.

## Consequences

- Different purchase prices across receipts are tracked (one `Lot` per
  receipt, each with its own `unit_cost`), without needing a row per
  physical object.
- `note_1/2/3` free text is available per batch (on `Lot`) and, for
  `SERIAL` items only, per physical object (on `ItemUnit`).
- The system carries an honest, statable limit: with `tracking=LOT` it
  cannot say "this specific pen is unit #447" — it can only say "a pen from
  Lot #2." This must be documented for users, not hidden.
- `SERIAL` items get the paginated grid-with-fill-down UX in the receiving
  form, because there really are 20 distinct laptops with 20 distinct
  serials — the row-per-unit model is *correct* there, just not for pens.
- Avoids generating on the order of a million meaningless rows a year for
  fungible consumables, where no audit statement about "unit #447" could
  ever be true anyway.

## Alternatives rejected

**One row per physical unit for every item, regardless of type.** Rejected
outright: for `LOT`-tracked goods the per-unit identity would be fictional
(nobody can look at a physical pen and know it is unit #447), and the
row-count cost compounds forever with no corresponding gain in traceability.

**A single `Lot` model used for both batches and physical units (with a
nullable serial field).** Rejected because it conflates two different
questions — "which batch was this issued from" vs. "which specific object is
this" — onto one table, and would let a `LOT`-tracked item accidentally grow
per-unit rows through inconsistent data entry.
