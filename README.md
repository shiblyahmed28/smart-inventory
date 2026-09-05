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

Everything outside Phase 0's scope, per the phase plan in CLAUDE.md §14:

- **Catalog** (Item, UoM, Identifier/barcode, QR, label printing) — Phase 1
- **Stock ledger** (`StockMovement`, `post_movement`, `StockLevel`, USB
  scanner mass scan) — Phase 2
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
