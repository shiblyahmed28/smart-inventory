# ADR-0001 — Union semantics for warehouse access

## Context

A user's accessible warehouse set is built from two sources: the
`RoleWarehouseAccess` rows of every `Role` they hold (via `UserRole`), and
any direct `UserWarehouseGrant` rows. A user commonly holds more than one
role — the canonical example from CLAUDE.md §5 is a user holding both
"Unit-1" (access to {Dhaka, Chattogram}) and "DMD" (access to {Dhaka,
Gazipur}).

Two ways to combine multiple sources were considered:

- **Union**: the accessible set is every warehouse granted by any role or
  grant. The example user sees {Dhaka, Chattogram, Gazipur}.
- **Intersection**: the accessible set is only warehouses granted by *all*
  of the user's roles. The example user would see only {Dhaka}.

## Decision

Union. `apps/core/scoping.accessible_warehouse_ids()` computes the set as
the union of every role's `RoleWarehouseAccess` plus unexpired
`UserWarehouseGrant` rows.

## Consequences

- Composing roles is additive, matching how organisations actually grant
  access: "give this person the Unit-1 role AND the DMD role" is expected to
  broaden, not narrow, what they can see.
- A role's warehouse grants can be reasoned about independently — assigning
  a new role to a user never silently revokes access the user already had
  through another role.
- Superusers and holders of `core.view_all_warehouses` bypass the union
  entirely via the `ALL_WAREHOUSES` sentinel, rather than being computed as
  "union of every warehouse" — this keeps that path O(1) and avoids the
  sentinel silently going stale as new warehouses are added.
- The seed data (`seed_demo`) demonstrates this directly: `viewer_unit1`
  (Unit-1 only) sees {Dhaka, Chattogram}; `viewer_dmd` (DMD only) sees
  {Dhaka, Gazipur}. A user holding both would see all three.

## Alternatives rejected

**Intersection.** Rejected because it makes role composition subtractive —
adding a second role to a user could *reduce* what they see, which is
surprising and does not match how "Unit-1 access" and "DMD access" are
actually granted in the organisation (each role independently authorises a
set of warehouses; holding a second authorisation is never meant to revoke
the first).

**Most-specific-role-wins.** Considered and rejected for the same reason as
intersection, plus it requires defining a total ordering over roles that
CLAUDE.md's data model has no natural way to express.
