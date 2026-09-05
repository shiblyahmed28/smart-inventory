import pytest
from django.db import IntegrityError, transaction

from apps.catalog.identifiers import (
    attach_identifier,
    issue_barcode,
    mod43_check_char,
    resolve,
    retire_identifier,
)
from apps.catalog.models import Category, Identifier, Item, UoM

pytestmark = pytest.mark.django_db


@pytest.fixture
def category():
    return Category.objects.create(code="ELEC", name_i18n={"en": "Electrical"})


@pytest.fixture
def piece():
    return UoM.objects.get(code="piece")


@pytest.fixture
def item(category, piece):
    return Item.objects.create(name_i18n={"en": "Switch"}, category=category, base_uom=piece)


@pytest.fixture
def other_item(category, piece):
    return Item.objects.create(name_i18n={"en": "Socket"}, category=category, base_uom=piece)


def test_issue_barcode_generates_spc_code128_value(item):
    identifier = issue_barcode(item, user=None)

    assert identifier.kind == Identifier.BARCODE
    assert identifier.source == Identifier.GENERATED
    assert identifier.value.startswith("SPC")
    assert len(identifier.value) == 13  # SPC + 9 digits + 1 check char
    payload, check_char = identifier.value[:-1], identifier.value[-1]
    assert mod43_check_char(payload) == check_char
    assert identifier.is_primary is True


def test_issue_barcode_sequence_increments(item, other_item):
    first = issue_barcode(item, user=None)
    second = issue_barcode(other_item, user=None)
    assert first.value != second.value


def test_second_barcode_on_same_item_is_not_primary(item):
    issue_barcode(item, user=None)
    second = issue_barcode(item, user=None)
    assert second.is_primary is False


def test_attach_identifier_stores_manufacturer_source(item):
    identifier = attach_identifier(
        item, Identifier.BARCODE, "0123456789012", source=Identifier.MANUFACTURER, user=None
    )
    assert identifier.source == Identifier.MANUFACTURER
    assert identifier.is_primary is True


def test_duplicate_active_value_raises_integrity_error(item, other_item):
    attach_identifier(item, Identifier.BARCODE, "DUP1", source=Identifier.MANUAL, user=None)
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            attach_identifier(
                other_item, Identifier.BARCODE, "DUP1", source=Identifier.MANUAL, user=None
            )


def test_retiring_and_reissuing_value_to_different_item(item, other_item):
    original = attach_identifier(item, Identifier.BARCODE, "REUSE1", source=Identifier.MANUAL, user=None)
    retire_identifier(original, user=None)

    reissued = attach_identifier(
        other_item, Identifier.BARCODE, "REUSE1", source=Identifier.MANUAL, user=None
    )

    assert resolve("REUSE1") == other_item
    original.refresh_from_db()
    assert original.valid_to is not None
    assert original.item == item
    assert reissued.item == other_item


def test_resolve_finds_by_any_kind(item):
    attach_identifier(item, Identifier.QR, "QR-VALUE-1", source=Identifier.MANUAL, user=None)
    assert resolve("QR-VALUE-1") == item
    assert resolve("QR-VALUE-1", kind=Identifier.QR) == item
    assert resolve("QR-VALUE-1", kind=Identifier.BARCODE) is None


def test_resolve_ignores_retired_identifiers(item):
    identifier = attach_identifier(
        item, Identifier.BARCODE, "RETIRED1", source=Identifier.MANUAL, user=None
    )
    retire_identifier(identifier, user=None)
    assert resolve("RETIRED1") is None


def test_resolve_returns_none_for_unknown_value():
    assert resolve("DOES-NOT-EXIST") is None


def test_two_primary_identifiers_same_item_kind_rejected(item):
    attach_identifier(item, Identifier.BARCODE, "PRIM1", source=Identifier.MANUAL, user=None)
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Identifier.objects.create(
                item=item,
                kind=Identifier.BARCODE,
                value="PRIM2",
                source=Identifier.MANUAL,
                is_primary=True,
            )


def test_rfid_and_ble_values_uppercased_on_save(item):
    identifier = attach_identifier(
        item, Identifier.RFID_EPC, " e2001234 ", source=Identifier.MANUAL, user=None
    )
    assert identifier.value == "E2001234"


def test_barcode_and_qr_values_case_sensitive(item):
    identifier = attach_identifier(
        item, Identifier.QR, " MixedCase123 ", source=Identifier.MANUAL, user=None
    )
    assert identifier.value == "MixedCase123"
