# ADR-0008 — Custom field uniqueness: generate a migration file, don't touch the DB from save()

## Context

`CustomFieldDefinition` (P1.3) lets an operator mark a custom field
`is_unique=True` — e.g. a `serial_no` field on Item should be unique across
the catalog. Enforcing this correctly is harder than it looks, because the
field lives inside `Item.custom_fields`, a JSONB blob, not a real column.

Two approaches were considered:

- **App-level uniqueness check**: on save, query
  `Item.objects.filter(custom_fields__serial_no=value).exists()` and reject
  if found. Simple, but has a genuine check-then-insert race — two
  concurrent requests can both pass the check before either commits, and
  both write the "unique" value.
- **A real partial unique index** on the JSONB path:
  ```sql
  CREATE UNIQUE INDEX ... ON catalog_item ((custom_fields->>'serial_no'))
  WHERE custom_fields ? 'serial_no';
  ```
  This is race-free — Postgres itself rejects the second concurrent insert
  — but it requires DDL, and DDL triggered from a model's `save()` method
  (i.e. from an admin form submission) means an uncontrolled schema change,
  and the accompanying table lock, fires on arbitrary user input with no
  review step. That is both an operational risk (locking a live table from
  a web request) and a security concern (a write path that mutates schema).

## Decision

Split the same way as the two options above suggest, rather than picking
one extreme:

- When a `CustomFieldDefinition` is saved with `is_unique=True` (and its
  unique-index migration hasn't been generated yet), the app **writes a
  Django migration file to disk** (`apps.catalog.migration_gen`) containing
  the `CREATE UNIQUE INDEX ... WHERE custom_fields ? 'key'` DDL as a
  `RunSQL` operation, dependent on the latest existing migration.
- **Nothing is applied.** The file just exists in
  `apps/catalog/migrations/` until an operator reviews it and runs
  `manage.py migrate` — the same review step every other migration in this
  project already goes through (CLAUDE.md §4: "migrations are reviewed
  before applying"). The admin UI surfaces a warning message naming the
  generated file so the operator knows a migration is waiting.
- `CustomFieldDefinition.unique_index_generated_at` tracks whether the file
  has already been written for the current `is_unique=True` state, so
  re-saving the definition (e.g. editing its label) doesn't regenerate the
  file on every save.

## Consequences

- Uniqueness, once the generated migration is actually applied, is fully
  race-free — enforced by Postgres itself, not by an app-level check that
  can lose a race.
- Until an operator applies it, `is_unique=True` is enforced nowhere yet.
  This is a deliberate, visible gap rather than a silent one: the admin
  message and the file's existence are the signal that a step remains.
  Contrast with the app-level-only alternative, which would look "done"
  immediately but carry a permanent, invisible race.
- No web request ever triggers schema-changing DDL. The riskiest operation
  in the whole feature — locking a production table via `CREATE UNIQUE
  INDEX` — only ever happens when a human runs `manage.py migrate` after
  reading the generated file.
- This only applies to `applies_to=ITEM`. `LOT` and `ITEM_UNIT` don't have
  real tables yet (Phase 10/2), so there is no `catalog_lot` or
  `catalog_item_unit` table to index — `CustomFieldDefinition.save()` only
  generates the migration when `applies_to == ITEM`.

## Alternatives rejected

**App-level uniqueness only, documented race.** Considered as the fallback
if migration-generation proved to be "more machinery than it's worth" (as
the P1.3 prompt explicitly allowed). Rejected because the race is real and
because generating the migration file costs relatively little — it's a
string template and a filesystem write, not a new subsystem — for a
meaningfully stronger guarantee once applied.

**Execute the DDL immediately from `save()`.** Rejected for the operational
and security reasons above: it turns an admin form submission into an
uncontrolled, unreviewed schema change and table lock.
