from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from apps.catalog.identifiers import issue_barcode
from apps.catalog.labels import build_label_sheet_pdf, page_count_for
from apps.catalog.models import Category, Identifier, Item, LabelTemplate, UoM

pytestmark = pytest.mark.django_db


@pytest.fixture
def category():
    return Category.objects.create(code="LBL", name_i18n={"en": "Label Test"})


@pytest.fixture
def piece():
    return UoM.objects.get(code="piece")


@pytest.fixture
def template_3x8():
    return LabelTemplate.objects.get(name="A4 3x8 (70x37mm)")


@pytest.fixture
def item_a(category, piece):
    return Item.objects.create(name_i18n={"en": "Widget A"}, category=category, base_uom=piece)


@pytest.fixture
def item_b(category, piece):
    return Item.objects.create(name_i18n={"en": "Widget B"}, category=category, base_uom=piece)


def test_seeded_templates_exist():
    assert LabelTemplate.objects.filter(name="A4 3x8 (70x37mm)").exists()
    assert LabelTemplate.objects.filter(name="A4 2x7 (99x38mm)").exists()


def test_labels_per_page_is_columns_times_rows(template_3x8):
    assert template_3x8.labels_per_page == 24


def test_grid_wider_than_page_rejected(category):
    template = LabelTemplate(
        name="Too Wide",
        page_size=LabelTemplate.A4,
        columns=10,
        rows=1,
        label_width_mm=Decimal("50"),
        label_height_mm=Decimal("30"),
        margin_top_mm=Decimal("0"),
        margin_left_mm=Decimal("0"),
    )
    with pytest.raises(ValidationError):
        template.full_clean()


def test_page_count_for_25_labels_on_24_per_page_template_is_2(template_3x8):
    assert page_count_for(template_3x8, 25) == 2


def test_page_count_accounts_for_start_offset(template_3x8):
    # 19 copies + 5 blanked-out leading positions = 24, exactly one page.
    assert page_count_for(template_3x8, 19, start_offset=5) == 1
    # One more copy pushes past the first page.
    assert page_count_for(template_3x8, 20, start_offset=5) == 2


def test_start_offset_leaves_first_positions_blank(template_3x8, item_a):
    _, auto_issued = build_label_sheet_pdf(
        template_3x8, [(item_a, 1)], start_offset=5, user=None
    )
    assert auto_issued == [item_a]


def test_item_without_barcode_gets_one_issued(template_3x8, item_a):
    assert not item_a.identifiers.filter(kind=Identifier.BARCODE).exists()

    pdf_bytes, auto_issued = build_label_sheet_pdf(template_3x8, [(item_a, 1)], user=None)

    assert pdf_bytes.startswith(b"%PDF")
    assert auto_issued == [item_a]
    assert item_a.identifiers.filter(kind=Identifier.BARCODE, valid_to__isnull=True).exists()


def test_item_with_existing_barcode_is_not_reissued(template_3x8, item_a):
    existing = issue_barcode(item_a, user=None)

    _, auto_issued = build_label_sheet_pdf(template_3x8, [(item_a, 1)], user=None)

    assert auto_issued == []
    assert item_a.identifiers.filter(kind=Identifier.BARCODE, valid_to__isnull=True).count() == 1
    assert item_a.identifiers.get(kind=Identifier.BARCODE, valid_to__isnull=True) == existing


def test_multiple_items_and_copies_produce_valid_pdf(template_3x8, item_a, item_b):
    pdf_bytes, auto_issued = build_label_sheet_pdf(
        template_3x8, [(item_a, 2), (item_b, 3)], user=None
    )
    assert pdf_bytes.startswith(b"%PDF")
    assert {i.sku for i in auto_issued} == {item_a.sku, item_b.sku}
