# SIMS — Spectrum Inventory Management System

A multi-warehouse inventory management system for Spectrum Engineering
Consortium and its government/enterprise clients in Bangladesh. See
`CLAUDE.md` for the full specification, `docs/phases/PHASE-0.md` for the
prompt-by-prompt build log this phase followed, and `docs/decisions/` for
the irreversible design choices and why they were made.

The system must work end to end with no scanning hardware at all — barcode,
RFID and BLE are accelerators added in later phases, never a dependency.

## What Phase 0 covers

Phase 0 is the foundation every later phase assumes, and deliberately has
**no inventory features at all** — no item, no stock, no barcode:

- Django + DRF backend, React + Vite + TypeScript frontend, Postgres, Redis
- Custom `User` model, `UserPreference`, and full RBAC: `Role`,
  `RoleWarehouseAccess`, `UserRole`, `UserWarehouseGrant`
- Warehouse scoping (`apps/core/scoping.py`) — the union-of-roles-plus-grants
  rule in CLAUDE.md §5, enforced on every scoped queryset and covered by an
  aggregate-query leak test
- Session-cookie auth with CSRF, rate-limited login, and a warehouse tree
  (`Warehouse` / recursive `Location`, including shared virtual locations:
  TRANSIT, QUARANTINE, DAMAGED, SCRAP)
- Four themes (`spectrum`, `light`, `dark`, `default`) and full Bengali/
  English bilingual UI, switchable at runtime with no flash of the wrong
  theme on reload
- A verified Bengali PDF pipeline (WeasyPrint + self-hosted Noto Sans
  Bengali) — conjuncts render as single joined glyphs, not broken hasanta
  sequences

At the end of Phase 0 you can log in, build a warehouse/location tree,
create roles with warehouse access, switch language and theme, and render a
correct Bengali PDF. That's it — and per CLAUDE.md, that's the correct amount
for this phase.

## What Phase 1 covers

Phase 1 is the catalog — everything that describes *what* an item is and
how it is identified. **There is still no stock and no quantities anywhere
in the system.** `Item` has no `qty_on_hand` field; on-hand quantity is
derived from the ledger starting in Phase 2, and a denormalised copy here
would just drift.

- Global (not warehouse-scoped) `Category` tree and `UoM` with per-category
  ratio conversion (`convert(qty, from_uom, to_uom)`); packaging is a
  separate per-item concept (`ItemPackaging`) — see CLAUDE.md §8 and
  ADR-0006
- `Item` with auto-generated, per-category SKUs (`{category_code}-{seq}`),
  immutability hooks for `tracking`/`base_uom` stubbed ready for Phase 2's
  stock-exists check
- `CustomFieldDefinition` — ad-hoc per-datatype-validated fields on
  `Item.custom_fields`, with `is_unique=True` writing (never applying) a
  partial-unique-index migration for an administrator to review — ADR-0008
- `Identifier` (barcode/QR/RFID/BLE) with issue/attach/retire/resolve;
  Code128-only generation (never EAN-13/UPC-A — those number spaces belong
  to GS1) with a mod-43 check character — ADR-0007
- SVG barcode/QR rendering with a real minimum module width, correct quiet
  zones, and EAN-13/UPC-A checksum validation for reading manufacturer codes
- Label sheet PDF generation (WeasyPrint) with `start_offset` so a
  partly-used physical sheet can be reused, plus a live PNG preview endpoint
- Full catalog UI: category tree, UoM list, custom field admin, item
  list/form (sections for stock rules, cost — gated on `core.view_costs` —
  packaging, custom fields, identifiers), a label-printing screen with a
  click-to-position start-offset grid, and CSV/XLSX bulk import with a
  mandatory dry run and an all-or-nothing confirm
- `make demo` now seeds ~60 items across 8 categories, mixing all three
  tracking modes, with Bengali names, packaging on several, two custom
  fields, and a generated barcode on every item

**The physical test that matters for this phase isn't in the test suite**:
print a real label sheet at 100% scale and scan it with a real USB scanner.
See `docs/phases/PHASE-1.md`'s closing section.

## Running it

See `SETUP.md` for prerequisites (Docker, Python 3.12+, Node 20+,
`poppler-utils`) and CentOS 7 production notes.

```bash
make demo     # docker compose up -d (postgres+redis) + migrate + seed_demo
make run      # Django on :8000
make front    # Vite dev server on :8400, proxies /api and /admin to :8000
```

Other targets: `make test` (backend pytest), `make lint` (ruff),
`make migrate`, `make shell`, `cd frontend && npm test` (vitest).

### Demo logins

All demo users have password `demo1234` (seeded by `make demo` /
`manage.py seed_demo`, which refuses to run unless `DEBUG=True`):

| Username | Role | Sees warehouses |
|---|---|---|
| `admin` | Administrator (superuser) | All (Dhaka, Gazipur, Chattogram) |
| `incharge_dhaka` | Store Incharge | Dhaka only |
| `approver_dhaka` | Store Approver | Dhaka only |
| `viewer_unit1` | Unit-1 | Dhaka, Chattogram |
| `viewer_dmd` | DMD | Dhaka, Gazipur |

`viewer_unit1` and `viewer_dmd` demonstrate the union rule from ADR-0001: a
user holding *both* the Unit-1 and DMD roles would see all three warehouses,
not just their overlap.

## Not yet implemented

Everything outside Phase 0/1's scope, per the phase plan in CLAUDE.md §14:

- **Stock ledger** (`StockMovement`, `post_movement`, `StockLevel`, USB
  scanner mass scan) — Phase 2. There is still no quantity anywhere in the
  system; every item shows in the catalog with zero notion of "how many".
- **Full RBAC UI** (role builder, permission grid, warehouse grid) — Phase 3
- **Dashboard** (KPIs, charts) — Phase 4. Deliberately not built yet: a
  dashboard designed against Phase 0's absence of real movement data gets
  designed around fake numbers and then rebuilt.
- **Reports** (registry, column picker, PDF/XLSX/CSV) — Phase 5
- **Requisition workflow** (request → approve → issue) — Phase 6
- **Warehouse-to-warehouse transfers** (via TRANSIT) — Phase 7
- **Putaway rules engine** — Phase 8
- **Notifications, email, reorder alerts, gate pass/challan** — Phase 9
- **Lot/serial/expiry/FEFO, damage, return** — Phase 10
- **Monthly report archive, advanced search, OTP login, SMS** — Phase 11
- **RFID + BLE observation layer, cycle counting, ABC analysis** — Phase 12

Also explicitly out of scope for the whole project (CLAUDE.md §1): general
ledger integration, manufacturing/BoM, multi-company tenancy, multi-currency,
sales orders/e-commerce, and multi-step procurement routes.
