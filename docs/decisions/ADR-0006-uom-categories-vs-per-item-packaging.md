# ADR-0006 — UoM categories vs. per-item packaging

## Context

CLAUDE.md originally modeled units of measure as `UoM` (code, name, category)
plus a `UoMConversion` pair table (`from_uom, to_uom, factor`) — "1 box = 100
piece". P1.0 amended §8 before Phase 1 started, because the pair-table
design has two real problems once "box" is actually a per-item packaging
fact rather than a dimensional unit:

- A box of pens holds 100; a box of pencils holds 50. If "box" were a single
  `UoM` row, it could not simultaneously convert to two different piece
  counts depending on which item it's attached to.
- A pair table (`from_uom, to_uom, factor`) permits inconsistent round-trips
  (g → kg → g ≠ identity unless every pair is kept in sync by hand) and
  needs graph traversal for any conversion not directly stored as a pair.

Two genuinely different things were being modeled as one:

- **Dimensionally fixed relationships**, true regardless of item: 1 kg =
  1000 g, 1 m = 100 cm. These belong in a shared, global table.
- **Packaging facts about a specific item**: this box, of this item, holds
  this many base units. These are per-item data, not units of measure.

## Decision

Split into two mechanisms, per the amended §8:

- `UoM`: `code, name_i18n, category (COUNT|WEIGHT|VOLUME|LENGTH|AREA),
  ratio_to_base, is_base_for_category`. Conversion within a category is
  `qty * from.ratio_to_base / to.ratio_to_base` — a ratio to a fixed base,
  not a pair table. Cross-category conversion is a hard error
  (`UoMConversionError`), enforced in `apps.catalog.models.convert()`.
- `ItemPackaging`: `item, name_i18n, qty_in_base, barcode_prefix,
  is_default_purchase, is_default_issue`. A fact about one item, editable on
  that item's form, with a global list view for bulk maintenance.

A DB constraint enforces exactly one `is_base_for_category=True` row per
category, and its `ratio_to_base` must be exactly 1 (`UoM.clean()`).

## Consequences

- Conversion is always correct by construction: converting through a shared
  base cannot produce an inconsistent round-trip the way a hand-maintained
  pair table can.
- "1 box = 100 pen" is edited on the Pen item, not in a global units screen
  — matching where a storekeeper actually expects to change it, and
  matching Odoo's own split (UoM categories vs. Product Packaging) for the
  same underlying reason.
- The ledger (Phase 2) stores `quantity_base` in `Item.base_uom`, always;
  `StockMovementLine` gets two nullable fields, `entered_uom` and
  `entered_packaging`, with exactly one set — never a single ambiguous
  "entered unit" column that would need to know which mechanism produced it.
- Editing a packaging's `qty_in_base` later (box of 100 → box of 120) does
  not change any historical quantity, because the base quantity was frozen
  into the ledger line at entry time (§8) — only future entries use the new
  ratio.

## Alternatives rejected

**Single `UoMConversion` pair table covering both cases**, i.e. treating
"box of 100 pens" as just another `UoM` row scoped somehow to an item.
Rejected because a `UoM` is meant to be a shared, item-independent unit
(kg, piece, litre) — bolting an item-scope onto it either duplicates a `UoM`
row per item×packaging combination (schema rot) or requires every
conversion query to first resolve which item it's for, which the ledger's
`quantity_base` design (§7) deliberately never needs to do.
