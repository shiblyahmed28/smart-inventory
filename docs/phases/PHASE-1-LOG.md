# Phase 1 log

Notes on what was surprising or required a judgment call while building
Phase 1, kept per PHASE-1.md's structure — read this before Phase 2.

## Identifier has no `item_unit` FK (P1.4 judgment call)

P1.4's prompt lists `item_unit (nullable)` as a field on `Identifier`
alongside the explicit instruction to leave the `lot` FK out entirely ("do
not create a stub Lot model"). `ItemUnit` doesn't exist yet either — it's a
Phase 2 model, and `apps.stock` is still an empty shell app. Adding a FK to
a model that doesn't exist would mean stubbing `ItemUnit`, which is exactly
what the `lot` instruction says not to do one line earlier. Treated this as
the same case: `Identifier` has no `item_unit` FK in Phase 1.
`identifiers.resolve()` resolves to `Item` only; per-unit resolution is a
Phase 2 addition once `ItemUnit` exists.

## WeasyPrint does not correctly render `<text>` inside an embedded `<svg>`

Discovered while building P1.6's label sheets: embedding a barcode SVG
(rendered by `python-barcode`'s `SVGWriter`, human-readable text included)
directly into label-sheet HTML and rendering with WeasyPrint produced bars
that displayed correctly but **silently dropped the human-readable text
underneath them** — even though the same SVG opened directly (or rendered
by any real SVG engine) shows the text correctly. A minimal repro (a bare
`<svg>` containing only a `<text>` element) confirmed the position/size
scaling is also wrong when the SVG carries a `viewBox`, not just that the
text is missing — this is a real limitation of WeasyPrint's bundled SVG
support, not a mistake in the barcode SVG itself.

Fix: `rendering.render_barcode()` gained an `include_text: bool` parameter.
Label sheets call it with `include_text=False` (bars only) and lay out the
human-readable code themselves as ordinary HTML text in the mono font —
going through WeasyPrint's real (and correct) text engine instead of its
SVG one. `render_barcode()`'s default (`include_text=True`) is unchanged for
every other caller, since a real SVG viewer (browser, scanner-verification
tooling) renders the baked-in text just fine.

## Django 5.1's `Context.__copy__` is broken under Python 3.14

The dev venv runs Python 3.14 (a preview release; Django 5.1 formally
supports 3.10–3.13). Any API test that rendered a page through Django's
template engine (`render_to_string`) while using the DRF/Django test
client crashed with `AttributeError: 'super' object has no attribute
'dicts'` — the test client's template-render instrumentation (used for
`assertTemplateUsed`, and active unconditionally under
`setup_test_environment()`) calls `copy.copy()` on the render `Context`,
and Django 5.1's `Context.__copy__` isn't compatible with how Python 3.14's
`copy` module now handles it. This is an environment version mismatch, not
a bug in this project's code.

Fix: `apps/catalog/labels.py` builds the label-sheet HTML with plain Python
string formatting instead of Django's template loader/engine, sidestepping
the instrumented-render signal entirely. Documented inline in
`labels.py` so a future reader doesn't "fix" this back to `render_to_string`
and reintroduce the crash. If the project's Python version is pinned down to
3.10–3.13 later, this workaround could be reverted, but there's no
correctness reason to.

## `python-barcode`'s EAN-13/UPC-A classes always recompute the check digit

Passing a full 13-digit EAN-13 (or 12-digit UPC-A) value to
`barcode.ean.EuropeanArticleNumber13` doesn't validate the trailing check
digit — it silently discards it and recomputes its own from the leading
12 digits. This means passing a value with a corrupted checksum would
render a barcode with a *different*, "corrected" trailing digit than the
one on file, with no error — the human-readable text and the actual bars
could then disagree. `rendering.render_barcode()` now validates the
checksum itself (recompute-and-compare) before rendering, raising
`BarcodeRenderError` on a mismatch, rather than trusting the library to
tell it something was wrong. See ADR-0007.

## `poppler-utils` moved from a dev/CI-only dependency to a production one

Phase 0 needed `pdftoppm` only for the Bengali PDF smoke test's PNG output —
never in a real request path. Phase 1's label-sheet preview endpoint
(`GET /api/catalog/labels/preview/`) shells out to `pdftoppm` at request
time to rasterize page 1 for the print UI, so `poppler-utils` is now a real
production runtime dependency, not just a dev-machine convenience. Updated
in `SETUP.md` (both the Ubuntu and CentOS 7 sections) so this doesn't get
missed when a production Dockerfile is eventually written.

## Custom field uniqueness: migration-generation chosen over app-level-only

P1.3 explicitly asked for this tradeoff to be reported rather than decided
silently. Went with generating (never applying) a real migration file
containing the partial unique index, over a purely app-level
check-then-insert (which has a real race). Full reasoning in ADR-0008.

## Skipped one P1.2 test as explicitly permitted

P1.2 asked for a test that "a packaging cannot be created for an item whose
base_uom category is WEIGHT with a fractional-count name" — skipped, per
the prompt's own "skip that last one if it needs contortion, just tell me"
allowance. The scenario as worded doesn't map cleanly onto the model as
built (packaging quantities are already unit-agnostic `Decimal` values, and
"fractional-count name" doesn't correspond to a validation this model
performs), so implementing it would have meant inventing a constraint the
rest of the spec never asked for.

## `Category`'s tree logic is duplicated from `Location`, not shared

P1.1 explicitly allowed either reusing `Location`'s tree helpers or
duplicating them ("if extracting a shared mixin means contorting either
model, duplicate instead and tell me"). Duplicated: `Location`'s path root
is the warehouse code and its `clean()` enforces parent/warehouse
consistency, neither of which has a `Category` equivalent (categories are
global). A shared mixin would need a "root prefix" hook with exactly one
implementation per model — more indirection than the ~15 duplicated lines
it would save.
