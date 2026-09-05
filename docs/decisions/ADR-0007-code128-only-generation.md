# ADR-0007 — Code128-only generation; EAN-13/UPC-A are read-only

## Context

CLAUDE.md §9 lists `EAN13` and `UPCA` alongside `CODE128`/`CODE39` as
symbologies the rendering layer supports. EAN-13 and UPC-A number spaces are
allocated by GS1 to specific companies for specific products — they are not
a free namespace an inventory system can safely mint values from. A
self-generated EAN-13 will, eventually, collide with a real retail product's
barcode, and every one of that product's scans elsewhere becomes ambiguous.

Two questions had to be answered before P1.4/P1.5 could be implemented:

1. Which symbology does the system *generate* new internal identifiers in?
2. What, if anything, do EAN-13/UPC-A get used for?

## Decision

- **Generate Code128 only.** `identifiers.issue_barcode()` produces values
  of the form `SPC` + a 9-digit zero-padded global sequence + a 1-character
  mod-43 check character (e.g. `SPC000000123X`), always rendered as Code128.
- **EAN-13/UPC-A are read/render-only**, for manufacturer-printed codes
  already on a physical product. `Identifier.source` distinguishes
  `GENERATED` from `MANUFACTURER`/`MANUAL`, and `rendering.render_barcode()`
  raises `BarcodeRenderError` if asked to render EAN-13/UPC-A for a
  `GENERATED` identifier — the two facts (symbology, source) are checked
  against each other at the one place that would otherwise let them drift
  apart silently.
- The check character uses the Code 39 mod-43 alphabet (43 symbols: 0–9,
  A–Z, and `- . $ / + %` and space), not a bespoke checksum. It's a
  well-known, already-standardized scheme (the same one GS1 itself uses for
  Code 39 check digits) that catches single-character and adjacent-swap
  transcription errors — the case that actually matters when a scanner is
  down and someone has to retype a code from a damaged label. It is
  independent of whatever start/stop/checksum bytes python-barcode embeds
  when actually drawing the Code128 bars.

## Consequences

- Every barcode this system ever *creates* is guaranteed collision-free
  against real-world retail products, by construction — there is no code
  path that could accidentally mint an EAN-13.
- Manufacturer barcodes can still be scanned, stored, and printed on a
  replacement label (e.g. a damaged original) — `attach_identifier(...,
  source=MANUFACTURER)` plus `render_barcode(..., symbology="EAN13")` — but
  the system will never generate a *new* one, and `render_barcode` actively
  refuses to launder a `GENERATED` identifier through an EAN-13/UPC-A
  rendering.
- `render_barcode` additionally validates any EAN-13/UPC-A checksum before
  rendering (recomputing the check digit and comparing), rather than
  silently accepting whatever digits are on file — python-barcode itself
  always *recomputes* the trailing check digit from the payload rather than
  validating one you pass in, which would otherwise let a corrupted stored
  value render as a different, "corrected" code with no error raised.

## Alternatives rejected

**A separate internal-vs-external symbology field, allowing EAN-13
generation "for internal use only".** Rejected outright — an EAN-13 printed
on an internal label is indistinguishable from a real one to any scanner or
downstream system that reads it, so "internal-only" is not a property a
barcode symbology can actually have. The only safe boundary is *never
generate one*, which is what CLAUDE.md's amendment already mandates.
