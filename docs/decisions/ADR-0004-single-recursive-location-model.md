# ADR-0004 — Single recursive `Location` model with virtual locations

## Context

A warehouse's physical space is a tree (zone → shed → rack → shelf → bin).
Separately, the system needs a handful of non-physical "places" stock can
sit: in transit between warehouses, in quarantine pending inspection,
damaged, or scrapped.

The naive design gives each of these its own table (`Rack`, `Shelf`,
`TransitLog`, `DamagedItemsList`, ...), each with its own status field and
its own query patterns.

## Decision

One recursive `Location` model (`apps/locations`) with a `kind` choice field
and a nullable `parent` self-FK. `kind` includes both physical kinds (ZONE,
SHED, RACK, SHELF, BIN, RECEIVING, STAGING) and virtual kinds (TRANSIT,
QUARANTINE, DAMAGED, SCRAP). Virtual locations have `warehouse = NULL` and
are shared across the whole deployment rather than belonging to one
warehouse.

A denormalised `path` field (e.g. `"WH-A/ZONE-1/RACK-03"`), maintained on
save and updated for all descendants when an ancestor is renamed, makes
subtree queries a `LIKE`/`startswith` prefix match instead of a recursive
query.

## Consequences

- A warehouse transfer is just two ordinary `StockMovement`s:
  `A → TRANSIT` then `TRANSIT → D`. The "A: −100 / In Transit: +100 / D:
  +100" picture falls out of the ledger with no special-case code, and no
  separate transfer-status table.
- Damage and scrap are movements *to* a location (`DAMAGED`, `SCRAP`), not a
  boolean or status column bolted onto a stock row — so the same ledger,
  reconciliation, and reporting machinery that handles a normal issue also
  handles damage, with no parallel code path.
- A return is a movement from a virtual `ISSUED`/`CUSTOMER`-style location
  back to `RECEIVING` or `QUARANTINE`, again with no new table.
- `ScopedQuerySet` for `Location` needs one explicit carve-out: virtual
  locations (`warehouse IS NULL`) must be visible to every scoped user via an
  explicit `OR`, documented in `apps/locations/models.py`
  (`LocationQuerySet._scope_q`), rather than happening to pass the filter by
  accident.
- This single choice is estimated to remove on the order of six tables that
  a naive design would otherwise need (one per virtual state, plus
  transfer/damage/return-specific tables).

## Alternatives rejected

**A separate table per virtual state, or a status enum on `StockLevel`.**
Rejected because both approaches special-case what is, structurally, just
"stock at a location" — every later report, reconciliation, and query would
need to know about N different places stock can be instead of one.

**A `status` column on stock rows to represent DAMAGED/SCRAP/etc.**
Explicitly rejected by CLAUDE.md §6: it would let stock be simultaneously
"in a location" and "in a status," which is exactly the kind of duplicated
state this design eliminates.
