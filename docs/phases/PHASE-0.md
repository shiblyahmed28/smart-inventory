# Phase 0 — Foundation

**Goal:** the skeleton every later phase assumes. No inventory features at all.

At the end of Phase 0 you can: log in, create warehouses and a location tree,
create roles with warehouse access, switch language, switch theme, and render a
Bengali PDF correctly. There is no item, no stock, no barcode.

That feels thin. It is the correct amount. Scoping, i18n and append-only base
classes are all retrofits from hell — they cost days now and weeks later.

**Estimated:** 11 prompts, 2–4 Claude Code sessions.

---

## Before you start

```bash
mkdir sims && cd sims && git init
# copy CLAUDE.md to the repo root
git add CLAUDE.md && git commit -m "Add project specification"
# copy inv-mockup.html to docs/reference/inv-mockup.html
```

Start Claude Code in the `sims/` directory. It reads `CLAUDE.md` automatically.

**Session hygiene:** at the start of every new session, say
`Read CLAUDE.md and docs/phases/PHASE-0.md. We are resuming at prompt P0.N.`
Then paste the prompt. Do not rely on Claude Code remembering the last session.

---

## P0.1 — Repository skeleton and Docker

```
Set up the repository skeleton described in CLAUDE.md §3.

Backend:
- Django 5.x project named `config` inside backend/, with split settings
  (base/dev/prod) and django-environ reading a .env file.
- Empty apps: core, accounts, locations, catalog, stock, requisitions,
  reports, notifications — under backend/apps/, each with an AppConfig whose
  name is "apps.<label>".
- DRF, django-cors-headers, psycopg[binary], celery, redis, pytest,
  pytest-django, factory-boy, ruff, django-extensions.
- pytest.ini, ruff config, .env.example documenting every variable.

Frontend:
- Vite + React 18 + TypeScript in frontend/, with the vite dev server proxying
  /api and /admin to http://localhost:8000 so the origin matches for session
  auth.
- vitest + @testing-library/react.

Infrastructure:
- docker-compose.yml with postgres:16 and redis:7 only. Named volumes.
  Postgres on 5433 to avoid colliding with anything already local.
- A Makefile with: up, down, migrate, run, front, test, lint, shell, seed.

Do not create any models yet. Do not add authentication yet.
Show me the file tree and the Makefile before writing anything else.
```

**Acceptance:** `make up && make migrate && make run` serves the Django welcome
page; `make front` serves the Vite page; `make test` runs zero tests and passes.

---

## P0.2 — Core base models and audit

```
In apps/core, create:

1. TimeStampedModel (abstract): created_at, updated_at, created_by,
   updated_by (FKs to settings.AUTH_USER_MODEL, null=True, on_delete=PROTECT).

2. An I18nField helper — a JSONField subclass with validation that the value is
   a dict of BCP-47 language code -> string, and that "en" is present.
   Plus a module function t(value, lang=None) that resolves to the active
   language, falling back to "en", then to any present key.

3. AuditLog per CLAUDE.md §13, with a helper record_audit(actor, action,
   instance, before, after, reason, request).

4. A current-request middleware exposing the request user, so TimeStampedModel
   can populate created_by/updated_by without every view passing it explicitly.

Write tests for t() covering: exact match, fallback to en, fallback to any key,
empty dict, and None.

Do not create the User model in this prompt.
```

**Acceptance:** `make test` green. `t({"bn": "স্টোর"}, "en")` returns the Bangla
string rather than raising.

---

## P0.3 — Custom User model

```
Create the custom User model in apps/accounts per CLAUDE.md §5, subclassing
AbstractUser and adding: employee_id (unique, nullable), designation, phone,
phone_verified (bool, default False).

Set AUTH_USER_MODEL in base settings. Register in Django admin.

This must be the FIRST migration involving auth. Confirm no migrations have
been applied against the default auth.User; if any have, tell me and stop —
we will drop the database volume and start clean rather than migrate around it.

Also create UserPreference: user (OneToOne), language (en|bn, default bn),
theme (spectrum|light|dark|default, default spectrum),
color_overrides (JSONB, default dict), use_bengali_numerals (bool, default False).
Create it automatically via a post_save signal on User.
```

**Acceptance:** `createsuperuser` works; a new user automatically has a
`UserPreference` row with `theme="spectrum"`.

> Swapping `AUTH_USER_MODEL` after migrations exist is genuinely painful. This is
> why it is prompt 3 and not prompt 30.

---

## P0.4 — Warehouse and location tree

```
In apps/locations, create Warehouse and Location per CLAUDE.md §6.

Location is a single recursive model with a `kind` choice field. Include the
virtual kinds (TRANSIT, QUARANTINE, DAMAGED, SCRAP) which have warehouse=NULL.

Add:
- A `path` field (text, e.g. "WH-A/ZONE-1/RACK-03") maintained on save,
  with an index, so subtree queries are a LIKE prefix rather than recursion.
- A model-level validator: a Location's parent must belong to the same
  warehouse; a virtual Location (warehouse=NULL) cannot have a parent with a
  warehouse.
- A `descendants()` and `ancestors()` method.
- A CHECK constraint preventing a Location being its own parent.

Tests: build a 4-level tree, assert path values, assert descendants() returns
the right set, assert the cross-warehouse-parent validator rejects, assert
renaming a mid-level node updates descendant paths.

No API yet — models, admin and tests only.
```

**Acceptance:** tests green; you can build the tree in Django admin.

---

## P0.5 — RBAC models

```
In apps/accounts, create Role, RoleWarehouseAccess, UserRole and
UserWarehouseGrant per CLAUDE.md §5.

Role permissions: use Django's built-in Permission M2M. Define custom
permissions in a Meta.permissions block on a dedicated `GlobalPermissions`
proxy model in apps/core so they are not tied to a table:
  view_all_warehouses, view_admin_dashboard, manage_roles, manage_users,
  manage_warehouses, adjust_stock, approve_requisition, transfer_stock,
  view_costs.

Note view_costs specifically: some roles should see quantities but not money.
Every report and serialiser that exposes unit_cost or value must check it.

Create a data migration seeding three system roles (is_system=True, not
deletable): Administrator, Store Incharge, Store Approver — with sensible
permission sets and no warehouse access rows (access is assigned per
deployment).

Tests: creating a role, assigning warehouses, assigning to a user, and that
a system role cannot be deleted.
```

**Acceptance:** the three seeded roles exist after `migrate`; deleting a system
role raises.

---

## P0.6 — Warehouse scoping (the critical one)

```
Implement warehouse scoping per CLAUDE.md §5 "Enforcement". This is the most
important prompt in Phase 0 — read that section again before starting.

1. apps/core/scoping.py with ALL_WAREHOUSES sentinel and
   accessible_warehouse_ids(user), cached on the request.
   Semantics: UNION across roles, plus direct grants with expires_at in the
   future or null. Superuser or core.view_all_warehouses returns the sentinel.

2. ScopedQuerySet with .for_user(user), reading WAREHOUSE_PATH off the model.

3. ScopedViewMixin for DRF that applies .for_user() in get_queryset().

4. Apply WAREHOUSE_PATH to Location (= "warehouse_id"). Note that virtual
   locations have warehouse=NULL — decide and document whether they are visible
   to everyone (they should be: TRANSIT is shared infrastructure). Implement
   that as an explicit OR, not as an accident of the filter.

5. Tests — all three defenses from CLAUDE.md §5:
   a. A parametrised test over every model defining WAREHOUSE_PATH: two
      warehouses, access to one, assert the other never appears.
      Write it so it discovers models by introspection, so a future model
      that declares WAREHOUSE_PATH is covered automatically.
   b. Union semantics: user with two roles granting {A,C,F} and {A,D,E} sees
      exactly {A,C,D,E,F}.
   c. AGGREGATE test: a Count/Sum over a scoped queryset for a scoped user
      equals the hand-computed value for their warehouses only.
      Do not skip this one.

6. A test asserting an expired UserWarehouseGrant does not grant access.
```

**Acceptance:** all scoping tests green. Deliberately break the filter in
`for_user` and confirm the test suite fails loudly — if it does not, the tests
are not doing their job.

---

## P0.7 — Auth and account API

```
Session auth endpoints in apps/accounts:
  POST /api/auth/login/       (username/email + password)
  POST /api/auth/logout/
  GET  /api/auth/me/          -> user, roles, permissions list,
                                 accessible warehouse ids, preferences
  PATCH /api/auth/preferences/ (language, theme, color_overrides,
                                use_bengali_numerals)

CSRF enabled; the frontend fetches /api/auth/csrf/ on boot.

Rate-limit login: 5 failures per username per 15 minutes, and per IP.
Log failures to AuditLog.

Validate color_overrides server-side: keys must be in an allowlist
(--accent, --bg, --surface, --ink, --body), values must match ^#[0-9a-fA-F]{6}$,
and the resulting --ink on --bg and --body on --surface pairs must pass
WCAG AA (4.5:1). Reject with a clear field error otherwise.

Tests including the contrast rejection path.
```

**Acceptance:** `/api/auth/me/` returns the correct warehouse id list for a
scoped user. Setting white text on a white background returns 400.

---

## P0.8 — Locations API

```
DRF viewsets for Warehouse and Location, using ScopedViewMixin.

- Warehouse: list/retrieve/create/update, no delete (deactivate only).
- Location: same, plus GET /api/locations/tree/?warehouse=<id> returning a
  nested tree in one query (fetch flat, assemble in Python — do not recurse
  the database).
- Permission checks: manage_warehouses required for write.
- i18n: name_i18n accepted as an object on write; on read return both the raw
  object and a resolved `name` for the request language.

Tests: a scoped user cannot create a location in a warehouse they cannot see,
and cannot see one either.
```

**Acceptance:** tree endpoint returns the 4-level structure; scoped user gets
403 creating outside their access.

---

## P0.9 — Frontend shell, themes, i18n

```
Build the React shell, porting docs/reference/inv-mockup.html.

1. src/theme/tokens.css — the four themes as [data-theme] blocks. Copy the
   light, dark and classic token sets from the mockup verbatim; classic becomes
   `spectrum`. Design the fourth, `default`, as a neutral slate/teal palette
   clearly distinct from Spectrum navy, using the identical token names.

2. Self-host Noto Sans Bengali, Tiro Bangla and IBM Plex Mono in
   frontend/public/fonts with @font-face — do NOT use the Google Fonts CDN.
   Government deployments are frequently air-gapped.

3. ThemeProvider: reads theme from /api/auth/me/, writes to
   /api/auth/preferences/, applies data-theme on <html> plus color_overrides
   as inline custom properties. An inline script in index.html reads a
   `sims-theme` cookie and sets data-theme before first paint so there is no
   flash.

4. i18next + react-i18next with en.json and bn.json. Default bn. Language from
   the user preference; also send it as Accept-Language on every request.
   A formatNumber helper: Western digits by default, Bengali digits only when
   use_bengali_numerals is on. A formatMoney helper using South Asian
   lakh/crore grouping (৳ 8,45,000 — not ৳ 845,000).

5. The app shell from the mockup: collapsible sidebar with nav groups, header
   with language toggle, footer with theme switcher. Use the mockup's class
   names and structure. Do not restyle it.

6. Login page, and a placeholder authenticated landing page.

No hardcoded colours anywhere — every colour is a var(--token). No hardcoded
user-visible strings — every one goes through t().
```

**Acceptance:** log in, switch all four themes and both languages, reload, and
the choices persist. Hard-reload shows no flash of the wrong theme. Grep the
`src/` tree for `#` hex colours outside `tokens.css` and find none.

---

## P0.10 — Bengali PDF smoke test

```
Set up WeasyPrint and prove Bengali renders correctly. Do this now, not later.

1. Install WeasyPrint and its system dependencies; document them in SETUP.md
   for both Ubuntu (dev) and the CentOS 7 production VM.
2. Bundle Noto Sans Bengali in backend/static/fonts and reference it with
   @font-face in a base PDF stylesheet, with a Latin fallback.
3. Management command `render_pdf_smoke_test` writing to /tmp, containing:
   - the conjunct string: ক্ষতিগ্রস্ত পণ্যের তালিকা
   - a hasanta/virama sequence: ট্র, ক্ষ, ঞ্জ, র‍্য
   - mixed script in one line: Warehouse-A / ওয়্যারহাউস-এ
   - currency both ways: ৳ 8,45,000 and ৳ ৮,৪৫,০০০
   - a table with a Bengali header and Latin numerals
4. Render the same content to PNG as well, so it can be checked in CI.

Report which system packages were needed. Then stop — I will inspect the PDF
visually before we go further.
```

**Acceptance:** open the PDF and look at it. Conjuncts must be single joined
glyphs, not separated letters with visible hasanta marks. If they break, fix it
now — this blocks every report and challan in the project.

---

## P0.11 — Seed, docs, close out

```
1. Management command `seed_demo` creating:
   - 3 warehouses (Dhaka Central, Gazipur Unit-1, Chattogram Depot) each with
     a zone/rack/shelf tree
   - the virtual locations (TRANSIT, QUARANTINE, DAMAGED, SCRAP)
   - roles: Administrator, Store Incharge, Store Approver, MD, DMD, Unit-1
   - RoleWarehouseAccess demonstrating the union case: Unit-1 -> {Dhaka,
     Chattogram}, DMD -> {Dhaka, Gazipur}
   - users: admin, incharge_dhaka, approver_dhaka, viewer_unit1, viewer_dmd
     (all password `demo1234`, and refuse to run if DEBUG is False)
   Idempotent — safe to re-run.

2. `make demo` = up, migrate, seed_demo.

3. README.md: what this is, what Phase 0 covers, how to run, the demo logins,
   and an explicit "not yet implemented" list.

4. SETUP.md: Ubuntu dev setup and CentOS 7 production notes, including the
   WeasyPrint system dependencies found in P0.10.

5. docs/decisions/ — write ADRs for the decisions already made:
   ADR-0001 union semantics for warehouse access
   ADR-0002 append-only ledger with derived StockLevel
   ADR-0003 lot-level tracking rather than a row per physical unit
   ADR-0004 single recursive Location model with virtual locations
   ADR-0005 session auth rather than JWT
   Each: context, decision, consequences, alternatives rejected.

6. Run the full test suite and ruff. Report anything outstanding.
```

**Acceptance:** a fresh clone + `make demo` + login as `viewer_unit1` shows
exactly two warehouses. Log in as `viewer_dmd`, see a different two. Log in as
`admin`, see all three.

---

## Phase 0 exit checklist

- [ ] `make demo` works from a fresh clone on a clean machine
- [ ] `viewer_unit1` sees exactly {Dhaka, Chattogram}; `viewer_dmd` sees exactly {Dhaka, Gazipur}
- [ ] The aggregate scoping test exists and fails when scoping is deliberately broken
- [ ] All four themes render; preference persists across reload; no flash on load
- [ ] Both languages switch, including the login page
- [ ] Bengali PDF conjuncts render correctly — inspected by eye
- [ ] No hex colours outside `tokens.css`
- [ ] No user-visible string outside `t()` / `gettext`
- [ ] Five ADRs written
- [ ] Test suite and ruff green

Do not start Phase 1 until every box is ticked. Phase 1 adds the catalog, and
the catalog assumes all of the above.

---

## The learning exercise for this phase

After P0.6 passes, **delete `apps/core/scoping.py` and rewrite it from
memory**, then run the tests. Scoping is the piece you will reason about in
every later phase; if you cannot rebuild it unaided, you do not own it, and you
will not spot the day it silently breaks.

---

## Notes for future sessions

- Prompts are numbered so any session can resume at a known point.
- If Claude Code proposes a model field that no prompt asked for, delete it.
  Speculative fields are the main source of schema rot.
- If it proposes changing scoping, append-only, or `post_movement` as the single
  entry point, say no. Those three are the spine.
- Keep a running `docs/phases/PHASE-0-LOG.md` noting anything that surprised
  you. Phase 5 you will want it.
