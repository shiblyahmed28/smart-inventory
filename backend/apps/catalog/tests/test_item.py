from decimal import Decimal
from unittest.mock import patch

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from apps.catalog.models import Category, Item, ItemPackaging, UoM

pytestmark = pytest.mark.django_db


@pytest.fixture
def category():
    return Category.objects.create(code="STA", name_i18n={"en": "Stationery"})


@pytest.fixture
def piece():
    return UoM.objects.get(code="piece")


def test_sku_auto_generated_sequentially_within_category(category, piece):
    item1 = Item.objects.create(name_i18n={"en": "Pen"}, category=category, base_uom=piece)
    item2 = Item.objects.create(name_i18n={"en": "Pencil"}, category=category, base_uom=piece)
    item3 = Item.objects.create(name_i18n={"en": "Eraser"}, category=category, base_uom=piece)

    assert item1.sku == "STA-00001"
    assert item2.sku == "STA-00002"
    assert item3.sku == "STA-00003"


def test_sku_sequence_independent_per_category(piece):
    cat_a = Category.objects.create(code="ELEC", name_i18n={"en": "Electrical"})
    cat_b = Category.objects.create(code="TOOL", name_i18n={"en": "Tools"})

    item_a = Item.objects.create(name_i18n={"en": "Switch"}, category=cat_a, base_uom=piece)
    item_b = Item.objects.create(name_i18n={"en": "Hammer"}, category=cat_b, base_uom=piece)

    assert item_a.sku == "ELEC-00001"
    assert item_b.sku == "TOOL-00001"


def test_manual_sku_collision_raises_integrity_error(category, piece):
    Item.objects.create(
        sku="MANUAL-1", name_i18n={"en": "Pen"}, category=category, base_uom=piece
    )
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Item.objects.create(
                sku="MANUAL-1", name_i18n={"en": "Pencil"}, category=category, base_uom=piece
            )


def test_manual_sku_left_untouched(category, piece):
    item = Item.objects.create(
        sku="MANUAL-42", name_i18n={"en": "Pen"}, category=category, base_uom=piece
    )
    assert item.sku == "MANUAL-42"


def test_tracking_change_blocked_when_can_change_tracking_returns_false(category, piece):
    item = Item.objects.create(name_i18n={"en": "Laptop"}, category=category, base_uom=piece)

    with patch.object(Item, "can_change_tracking", return_value=False):
        item.tracking = Item.SERIAL
        with pytest.raises(ValidationError):
            item.save()


def test_tracking_change_allowed_in_phase_1(category, piece):
    item = Item.objects.create(name_i18n={"en": "Laptop"}, category=category, base_uom=piece)
    item.tracking = Item.SERIAL
    item.save()
    item.refresh_from_db()
    assert item.tracking == Item.SERIAL


def test_base_uom_change_blocked_when_can_change_base_uom_returns_false(category, piece):
    dozen = UoM.objects.get(code="dozen")
    item = Item.objects.create(name_i18n={"en": "Pen"}, category=category, base_uom=piece)

    with patch.object(Item, "can_change_base_uom", return_value=False):
        item.base_uom = dozen
        with pytest.raises(ValidationError):
            item.save()


def test_item_packaging_qty_in_base_must_be_positive(category, piece):
    item = Item.objects.create(name_i18n={"en": "Pen"}, category=category, base_uom=piece)
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            ItemPackaging.objects.create(
                item=item, name_i18n={"en": "Box"}, qty_in_base=Decimal("0")
            )


def test_item_packaging_positive_qty_succeeds(category, piece):
    item = Item.objects.create(name_i18n={"en": "Pen"}, category=category, base_uom=piece)
    packaging = ItemPackaging.objects.create(
        item=item, name_i18n={"en": "Box of 100"}, qty_in_base=Decimal("100")
    )
    assert packaging.qty_in_base == 100
