# Phase 1 — Catalog and Identification

**Goal:** everything that describes *what* a thing is, and how it is identified.
No stock, no quantities, no movements. Phase 2 adds those.

At the end of Phase 1 you can: build a category tree, define units and
packaging, create items with custom fields, generate barcodes and QR codes,
print a scannable label sheet, and bulk-import a catalog from a spreadsheet.

**Estimated:** 12 prompts, 3–5 Claude Code sessions.

---

## P1.0 — Commit, and amend the spec

Do this before opening Claude Code.

```bash
cd sims
git add -A
git commit -m "Phase 0: foundation — auth, RBAC, scoping, locations, themes, i18n"
git tag phase-0
```

Then apply four amendments to `CLAUDE.md`. Two come from your Phase 0 findings;
two are corrections Phase 1 forces.

### Amendment 1 — §2, WeasyPrint row

Replace the note with:

> WeasyPrint 69+ is pure Python — no Pango, no Cairo, no system libraries.
> Bengali shaping is handled internally and was verified in Phase 0.
> `poppler-utils` is needed only for PDF→PNG conversion in tests.

### Amendment 2 — §4, add to conventions

> **Dev proxy and CSRF.** Vite's `changeOrigin: true` rewrites the `Origin`
> header and silently breaks Django's CSRF origin check. Either leave
> `changeOrigin` off, or list the Vite origin in `CSRF_TRUSTED_ORIGINS`.
> Symptom is a 403 on every POST that no unit test catches, because tests do
> not go through the proxy.

### Amendment 3 — §8, replace the whole section

> ## 8. Units of measure and packaging
>
> **Two separate mechanisms. Do not merge them.**
>
> **Global UoM conversion** is for dimensionally fixed relationships that are
> true regardless of item: 1 kg = 1000 g, 1 m = 100 cm. Model as a ratio to a
> category base, not a graph of pairs:
>
> ```
> UoM    code, name_i18n, category (COUNT|WEIGHT|VOLUME|LENGTH|AREA),
>        ratio_to_base (Decimal), is_base_for_category
> ```
>
> Conversion within a category is `qty * from.ratio_to_base /
> to.ratio_to_base`. Cross-category conversion is an error. A pair table would
> permit inconsistent round-trips (g→kg→g ≠ identity) and require traversal.
>
> **Per-item packaging** is for everything else, because it is a fact about the
> item and not about the units:
>
> ```
> ItemPackaging    item, name_i18n, qty_in_base (Decimal),
>                  barcode_prefix (nullable), is_default_purchase,
>                  is_default_issue
> ```
>
> A box of pens holds 100; a box of pencils holds 50. "Box" is not a unit — it
> is a package of a specific item. Odoo makes the same split (UoM categories vs.
> Product Packaging) for the same reason.
>
> Your settings screen — "1 box = 100 pen" — is `ItemPackaging`, edited on the
> item, with a global list view for bulk maintenance.
>
> The ledger stores `quantity_base` in `Item.base_uom` always. Receiving "3
> boxes" stores `300`, plus `entered_qty=3` and `entered_packaging=<Box of
> 100>`. If someone later edits the box to 120, history is unchanged, because
> the base quantity was frozen at entry.
>
> **`StockMovementLine.entered_uom` becomes two nullable fields**:
> `entered_uom` and `entered_packaging`. Exactly one is set.

### Amendment 4 — §9, add after the "encode only an opaque key" rule

> **Never generate EAN-13 or UPC-A codes.** Those number spaces are allocated by
> GS1 to specific companies. A self-generated EAN-13 will eventually collide
> with a real product and corrupt a scan. Generate **Code128** internal codes
> only. EAN-13 and UPC-A are supported for *reading and storing* manufacturer
> barcodes, never for issuing.

Commit the amendments separately:

```bash
git add CLAUDE.md && git commit -m "Amend spec: UoM/packaging split, no generated EAN-13, WeasyPrint 69, CSRF proxy note"
```

---

## P1.1 — Category tree and units

```
Read CLAUDE.md, including the amended §8. Starting Phase 1.

In apps/catalog:

1. Category — recursive, same shape as Location: parent FK to self, code,
   name_i18n, path field maintained on save with an index, is_active.
   Reuse the tree helpers from Location if they generalise; if extracting a
   shared mixin means contorting either model, duplicate instead and tell me.
   Categories are NOT warehouse-scoped — the catalog is global.

2. UoM per the amended §8: code, name_i18n, category, ratio_to_base,
   is_base_for_category.
   - Constraint: exactly one is_base_for_category=True per category, and its
     ratio_to_base must be 1.
   - convert(qty, from_uom, to_uom) raising on cross-category conversion.

3. Data migration seeding: piece, dozen, gross (COUNT); g, kg, tonne (WEIGHT);
   ml, litre (VOLUME); mm, cm, m (LENGTH); sq_m (AREA). Bengali names for all.

Tests: tree paths, category rename cascading to descendant paths, conversion
round-trip identity (g→kg→g), cross-category conversion raising, and the
one-base-per-category constraint rejecting a second base.
```

**Acceptance:** `convert(1500, g, kg)` returns exactly `1.5` as a Decimal.
`convert(1, kg, litre)` raises.

---

## P1.2 — Item and packaging

```
Item in apps/catalog:

  sku (unique, indexed), name_i18n, description_i18n,
  category (PROTECT), base_uom (PROTECT),
  tracking (NONE|LOT|SERIAL, default NONE),
  standard_cost (Decimal 18,4, nullable),
  reorder_point, min_qty, max_qty (Decimal 18,6, nullable),
  lead_time_days (int, nullable),
  shelf_life_days (int, nullable),
  is_active, custom_fields (JSONB, default dict)

ItemPackaging per amended §8.

Three rules to enforce at the model layer:

1. `tracking` is immutable once any stock exists for the item. Phase 1 has no
   stock, so implement the hook now as a method `can_change_tracking()`
   returning True, with a TODO referencing Phase 2. Do not skip it — write the
   test asserting the check is called on save, so Phase 2 only has to change
   the body.

2. `base_uom` is immutable once any stock exists. Same treatment.

3. SKU generation: an SkuSequence model with a per-category or global pattern
   (e.g. "{category_code}-{seq:05d}"). Auto-fill on create if sku is blank;
   always editable. Uniqueness is enforced by the DB, and a collision on a
   manually entered SKU must return a clean field error, not a 500.

Tests: SKU auto-generation and its sequence, manual SKU collision handling,
packaging qty_in_base must be > 0, and that a packaging cannot be created for
an item whose base_uom category is WEIGHT with a fractional-count name — skip
that last one if it needs contortion, just tell me.
```

**Acceptance:** creating 3 items in a category yields sequential SKUs; a
duplicate manual SKU returns a 400 with a field-level message.

---

## P1.3 — Custom fields

```
CustomFieldDefinition in apps/catalog:
  applies_to (ITEM|LOT|ITEM_UNIT), key (slug), label_i18n,
  datatype (TEXT|NUMBER|DATE|BOOL|CHOICE), choices (JSONB, nullable),
  is_required, is_unique, help_text_i18n, display_order, is_active

Validation of Item.custom_fields against the active definitions on save:
unknown keys rejected, required keys present, datatypes coerced and checked,
CHOICE values within the allowed set.

On is_unique — be careful and be honest with me about the tradeoff:

  App-level uniqueness checking has a race between check and insert. The
  correct fix is a functional unique index on the JSONB path:
    CREATE UNIQUE INDEX ... ON catalog_item ((custom_fields->>'serial_no'))
    WHERE custom_fields ? 'serial_no';

  Implement it this way: when a definition is saved with is_unique=True,
  generate a migration file that creates the index. Do NOT execute DDL at
  runtime from a save() method — that is a lock and a security problem.
  Instead, write the migration to disk and surface a message in the admin
  telling the operator to review and apply it.

  If that is more machinery than it is worth, say so and implement app-level
  validation only, but document the race in the docstring and in an ADR. Your
  call — tell me which you chose and why.

Add a GIN index on custom_fields.

Tests: each datatype, required enforcement, unknown-key rejection, CHOICE
validation, and whichever uniqueness path you implemented.
```

**Acceptance:** an item with a custom field `warranty_months` typed as NUMBER
rejects `"abc"` with a clear error naming the field.

> This prompt asks Claude Code to make a judgment call and report it. That is
> deliberate — the DDL-generation approach is genuinely arguable, and you want
> the reasoning surfaced rather than a silent choice.

---

## P1.4 — Identifiers

```
Identifier per CLAUDE.md §9, in apps/catalog:
  kind (BARCODE|QR|RFID_EPC|BLE_MAC), value, item (CASCADE),
  item_unit (nullable), lot (nullable, leave the FK out for now and add in
  Phase 10 — do not create a stub Lot model), is_primary,
  valid_from, valid_to (nullable), issued_by, source (GENERATED|MANUFACTURER|MANUAL)

Constraints:
- Partial unique index: UNIQUE (kind, value) WHERE valid_to IS NULL
- At most one is_primary=True per (item, kind) among active rows
- value normalisation on save: strip whitespace, uppercase RFID_EPC and
  BLE_MAC, leave BARCODE/QR case-sensitive

Service functions in apps/catalog/identifiers.py:
  issue_barcode(item, *, user) -> Identifier
  attach_identifier(item, kind, value, *, source, user) -> Identifier
  retire_identifier(identifier, *, user)   # sets valid_to, never deletes
  resolve(value, kind=None) -> Item | ItemUnit | None

`resolve` is the single lookup every scan path will use from Phase 2 onward.
It searches active identifiers only, and must be a single indexed query.

Generated barcode format — per amended CLAUDE.md §9, Code128 only, never
EAN-13. Use: SPC + 9-digit zero-padded sequence + 1 mod-43 check character.
Store the full string as the value. Explain your check-character choice.

Tests: reissuing a retired value succeeds; issuing a duplicate active value
raises IntegrityError; resolve() finds by any kind; resolve() ignores retired
identifiers; two is_primary rows for the same (item, kind) are rejected.
```

**Acceptance:** retire a barcode, reissue the same string to a different item,
and `resolve()` returns the new item while the audit history still shows the
old one.

---

## P1.5 — Barcode and QR rendering

```
apps/catalog/rendering.py:

  render_barcode(value, symbology, *, module_width_mm, height_mm) -> SVG string
  render_qr(value, *, size_mm, ecc_level) -> SVG string

Requirements that determine whether labels actually scan — get these right:

- Output SVG, not PNG. Raster barcodes at print size produce blurry bars and
  scan failures. python-barcode's SVGWriter, qrcode's SvgPathImage.
- Minimum X-dimension (narrow bar width) 0.33 mm / 13 mil. Reject smaller with
  a clear error rather than silently producing an unscannable label.
- Quiet zone: 10x module width on both sides for Code128. Include it in the
  SVG viewBox — do not rely on the label template's padding.
- Human-readable text below the bars, in the mono font, always. Scanners fail;
  people type.
- QR: ECC level M by default, quiet zone 4 modules.

Supported symbologies: CODE128 (default), CODE39, EAN13, UPCA — the latter two
render-only, for manufacturer codes already stored. render_barcode must refuse
to render EAN13/UPCA for an Identifier whose source is GENERATED.

Tests: SVG is well-formed XML, the module width floor is enforced, the quiet
zone is present in the viewBox, an EAN13 checksum validates, and rendering a
GENERATED identifier as EAN13 raises.
```

**Acceptance:** render a Code128 SVG at 0.33 mm, print it at 100% scale, scan it
with your USB scanner. It must read on the first try. Do this with real paper —
it is the whole point of the phase.

---

## P1.6 — Label sheets

```
Label sheet PDF generation via WeasyPrint.

LabelTemplate model: name, page_size (A4|Letter), columns, rows,
label_width_mm, label_height_mm, margin_top/left_mm, gutter_x/y_mm,
show_sku, show_name, show_category, show_price, barcode_symbology,
barcode_height_mm, module_width_mm

Seed two templates: "A4 3x8 (70x37mm)" and "A4 2x7 (99x38mm)".

  POST /api/catalog/labels/  {template_id, items: [{item_id, copies}],
                              start_offset}
  -> PDF

start_offset skips N label positions so a partly used sheet can be reused.
That single feature is the difference between the module being used and not.

Rules:
- @page size set in mm with zero margin; positioning is absolute from the
  template's own margins. Do not let WeasyPrint's default margins interfere.
- Print CSS only — no screen stylesheet, no themes. Labels are black on white.
- Bengali item names must render; reuse the Phase 0 font setup.
- Long names truncate with ellipsis at 2 lines. Never wrap into the barcode.
- If an item has no active BARCODE identifier, issue one automatically and say
  so in the response.

Also: GET /api/catalog/labels/preview/ returning PNG of page 1 for the UI.

Tests: page count for 25 labels on a 24-per-page template is 2; start_offset=5
leaves the first 5 positions blank; an item without a barcode gets one issued.
```

**Acceptance:** print a real A4 sheet on a real printer at 100% scale (not "fit
to page" — that rescales and breaks the module width). Every label scans.

---

## P1.7 — Catalog API

```
DRF viewsets: Category, UoM, Item, ItemPackaging, CustomFieldDefinition,
Identifier.

- Categories and Items are global, NOT warehouse-scoped. Do not apply
  ScopedViewMixin. Write a comment saying so explicitly, because the next
  person will assume it was an oversight.
- `manage_catalog` permission for writes — add it to the GlobalPermissions
  proxy and to the Administrator seeded role.
- **view_costs enforcement**: standard_cost must be omitted from the serialised
  output entirely — not nulled, omitted — for users lacking core.view_costs.
  Write the test asserting the key is absent from the response body.
- Item list: filters on category (including descendants via path prefix),
  tracking, is_active, custom field values; search across sku, name_i18n->>'en',
  name_i18n->>'bn', and identifier values.
- GET /api/catalog/resolve/?value=<code> -> the item, using identifiers.resolve.
  This is the endpoint every scanner in Phase 2 will call. Keep it fast and
  keep its response shape stable.
- Soft delete only: DELETE sets is_active=False. An item referenced by an
  identifier or packaging cannot be hard-deleted.

Tests: view_costs omission, descendant category filtering, resolve by each
identifier kind, and search matching a Bengali name.
```

**Acceptance:** `GET /api/catalog/resolve/?value=SPC000000123X` returns the item
in one query. A user without `view_costs` gets a response with no `standard_cost`
key at all.

---

## P1.8 — Frontend: categories, units, custom fields

```
React pages under features/catalog:

1. Category tree — drag-free, expand/collapse, inline add child, rename with
   both languages side by side in one form. Reuse the location tree component
   from Phase 0 if it generalises cleanly; fork it if not.

2. UoM settings — grouped by category, showing ratio_to_base, read-only for
   seeded units.

3. Custom field definitions — list plus form, with the datatype driving which
   extra inputs appear (choices only for CHOICE, etc).

All strings through t(). All colours via tokens. Follow the mockup's card,
table and form patterns — do not invent new ones.
```

---

## P1.9 — Frontend: item management

```
Item list and item form.

List: the mockup's table pattern, server-side pagination, column filters,
search box, category tree filter in a sidebar. Bulk-select for label printing.

Form, in sections:
  Basics       sku (with "auto" toggle), name en/bn, description, category,
               base_uom, tracking
  Stock rules  reorder_point, min, max, lead_time_days, shelf_life_days
  Cost         standard_cost — hide the entire section without view_costs
  Packaging    inline editable rows: name, qty_in_base, defaults
  Custom       rendered from CustomFieldDefinition, respecting datatypes
  Identifiers  list active ones with kind badges; "Generate barcode" button;
               "Attach existing" for manufacturer codes; retire action with
               a confirm

The tracking selector needs a plain-language explanation next to it, in both
languages, because it is the one field a storekeeper will get wrong:
  NONE   — quantity only. Cleaning supplies, loose hardware.
  LOT    — track by purchase batch. Pens, cable, cement. Different prices per
           batch, notes per batch.
  SERIAL — track every single piece. Laptops, meters, machinery.
And a warning that it cannot be changed once stock exists.
```

**Acceptance:** create a SERIAL-tracked item with two custom fields and a
generated barcode, entirely through the UI, in Bangla.

---

## P1.10 — Label printing UI

```
A label printing page:
- Pick a template, see a visual sheet preview with the label grid
- Add items by search or barcode scan, set copies per item
- Click a grid cell to set start_offset visually — this is much better than a
  number input and takes about the same effort
- "Print" downloads the PDF

Also a "Print labels" bulk action from the item list that lands here
pre-populated.

Add a short printing-instructions panel: print at 100% / actual size, never
"fit to page", and verify one label with a scanner before printing 200.
```

---

## P1.11 — Bulk import

```
Catalog import from CSV and XLSX.

  POST /api/catalog/import/  (file) -> a dry-run report, no writes
  POST /api/catalog/import/confirm/  (token) -> applies

The dry run is mandatory — never write on first upload. It returns per-row
status (create / update / error) with the field and reason for each error, and
counts. The UI shows it as a table with errors highlighted before an Apply
button appears.

Columns: sku, name_en, name_bn, category_code, base_uom_code, tracking,
standard_cost, reorder_point, plus cf_<key> for custom fields and
pkg_<name>=<qty> for packaging.

Rules:
- Match on sku. Blank sku means create with auto-SKU.
- Unknown category_code is an error, never an auto-create — auto-creating
  categories from typos is how catalogs rot.
- The whole confirm runs in one transaction. All or nothing.
- Cap at 5000 rows per file with a clear message above that.
- Import an audit summary row recording who, when, counts, and the filename.

Tests: dry run writes nothing, a bad row blocks the whole confirm, unicode
Bengali names survive the round trip, and a 5001-row file is rejected cleanly.
```

**Acceptance:** import 200 items from a spreadsheet with two deliberate errors;
nothing is written; fix the two rows; import succeeds.

---

## P1.12 — Seed, docs, close out

```
1. Extend seed_demo with a realistic catalog: ~60 items across 8 categories
   (Electrical, Cable, Tools, Safety, Stationery, IT Equipment, Plumbing,
   Consumables), mixing all three tracking modes, with Bengali names, packaging
   on several, custom field definitions for warranty_months and voltage_rating,
   and generated barcodes on all.
   Still idempotent.

2. Update README: what Phase 1 added, and the updated "not yet implemented"
   list. State plainly that there is no stock yet — quantities come in Phase 2.

3. ADRs for anything decided in this phase:
   ADR-0006 UoM categories vs per-item packaging
   ADR-0007 Code128-only generation, EAN-13 read-only
   ADR-0008 custom field uniqueness approach (whichever you chose in P1.3)

4. Full test suite, ruff, tsc. Report anything outstanding.
```

---

## Phase 1 exit checklist

- [ ] `make demo` seeds ~60 items with barcodes, from a dropped DB
- [ ] A printed label sheet scans on the first try, on real paper, with your real scanner
- [ ] `resolve()` finds an item by barcode in a single query
- [ ] A user without `view_costs` gets responses with no `standard_cost` key present
- [ ] Categories and items are explicitly documented as unscoped
- [ ] Bengali item names render correctly in the UI, in labels, and in search
- [ ] Bulk import dry-run blocks on error and writes nothing
- [ ] `tracking` and `base_uom` immutability hooks exist with tests, ready for Phase 2
- [ ] Three ADRs written
- [ ] Test suite, ruff, tsc green
- [ ] Committed and tagged `phase-1`

---

## The physical test that matters

Everything else in this phase is code you can verify with tests. The label
print is not. Print an A4 sheet at 100% scale on the printer that will actually
be used, and scan ten labels with the actual scanner.

Barcodes that look perfect on screen and fail on paper are the single most
common failure in inventory projects, and the causes are all physical: printer
scaling, module width below 13 mil, missing quiet zone, toner spread on cheap
paper. If it fails, the fix is in P1.5's parameters, and it is much cheaper to
find now than after Phase 2 is built on top.

---

## Notes

- Phase 1 has no quantities. If a prompt tempts Claude Code toward a `stock` or
  `qty_on_hand` field on Item, refuse. That number is derived in Phase 2 and a
  denormalised copy on Item would immediately drift.
- The external-system API ingestion you mentioned is deliberately not here.
  Bulk import covers the practical need now; a live integration should be built
  against a stable ledger, so it belongs after Phase 2.
- Keep appending to `docs/phases/PHASE-1-LOG.md`.
