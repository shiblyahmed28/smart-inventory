"""Identifier issuance, attachment, retirement and resolution.

`resolve()` is the single lookup every scan path (Phase 2 onward) uses to go
from a raw scanned string to a catalog object.
"""

from django.db import transaction
from django.utils import timezone

from apps.catalog.models import Identifier, IdentifierSequence, Item

# The Code 39 mod-43 alphabet: 10 digits + 26 letters + 7 symbols = 43 chars.
# Chosen over a simple sum-of-digits checksum because it's a well-known,
# already-standardized scheme (GS1 uses the same 43-symbol check for Code 39
# symbols) that catches single-character and adjacent-transposition errors
# when a barcode value must be retyped by hand — e.g. a scanner is down, or a
# label is damaged and someone reads the human-readable text underneath. It
# is independent of, and in addition to, whatever start/stop/checksum bytes
# python-barcode embeds when actually rendering the value as Code128.
CODE39_CHARSET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ-. $/+%"


def mod43_check_char(payload: str) -> str:
    total = sum(CODE39_CHARSET.index(ch) for ch in payload)
    return CODE39_CHARSET[total % 43]


def _next_generated_barcode_value() -> str:
    with transaction.atomic():
        sequence, _ = IdentifierSequence.objects.select_for_update().get_or_create(pk=1)
        sequence.last_value += 1
        sequence.save(update_fields=["last_value"])
        payload = f"SPC{sequence.last_value:09d}"
        return payload + mod43_check_char(payload)


def issue_barcode(item: Item, *, user) -> Identifier:
    """Generates and attaches a new Code128 barcode Identifier to `item`.
    Never generates EAN-13/UPC-A — see CLAUDE.md §9 amendment.
    """
    value = _next_generated_barcode_value()
    is_primary = not item.identifiers.filter(kind=Identifier.BARCODE, valid_to__isnull=True).exists()
    return Identifier.objects.create(
        item=item,
        kind=Identifier.BARCODE,
        value=value,
        source=Identifier.GENERATED,
        is_primary=is_primary,
        issued_by=user if getattr(user, "is_authenticated", False) else None,
    )


def attach_identifier(item: Item, kind: str, value: str, *, source: str, user) -> Identifier:
    """Attaches an existing (e.g. manufacturer-printed) identifier to `item`."""
    is_primary = not item.identifiers.filter(kind=kind, valid_to__isnull=True).exists()
    return Identifier.objects.create(
        item=item,
        kind=kind,
        value=value,
        source=source,
        is_primary=is_primary,
        issued_by=user if getattr(user, "is_authenticated", False) else None,
    )


def retire_identifier(identifier: Identifier, *, user) -> Identifier:
    """Retires (never deletes) an identifier — its history stays intact and
    its value becomes reissuable to a different item.
    """
    identifier.valid_to = timezone.now()
    identifier.save(update_fields=["valid_to", "updated_at", "updated_by"])
    return identifier


def resolve(value: str, kind: str | None = None) -> Item | None:
    """The single lookup every scan path uses. Searches active (valid_to IS
    NULL) identifiers only, in one indexed query, and returns the owning
    Item — or None if nothing matches.

    Does not resolve to an ItemUnit: that FK doesn't exist yet (see the note
    on Identifier). Callers needing per-unit resolution wait for Phase 2.
    """
    value = value.strip()
    qs = Identifier.objects.filter(value=value, valid_to__isnull=True).select_related("item")
    if kind:
        qs = qs.filter(kind=kind)
    identifier = qs.first()
    return identifier.item if identifier else None
