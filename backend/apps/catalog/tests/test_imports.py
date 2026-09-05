import io

import pytest

from apps.catalog import imports as catalog_imports
from apps.catalog.models import CatalogImportLog, Category, Item, UoM

pytestmark = pytest.mark.django_db


def _csv_file(text: str, name: str = "items.csv"):
    f = io.BytesIO(text.encode("utf-8"))
    f.name = name
    return f


@pytest.fixture
def category():
    return Category.objects.create(code="IMPORT", name_i18n={"en": "Import Test"})


@pytest.fixture
def piece():
    return UoM.objects.get(code="piece")


def _good_csv(category, piece):
    return _csv_file(
        "sku,name_en,name_bn,category_code,base_uom_code,tracking,standard_cost,reorder_point\n"
        f",Cement Bag,সিমেন্ট ব্যাগ,{category.code},{piece.code},NONE,10.50,5\n"
        f",Steel Rod,স্টিল রড,{category.code},{piece.code},LOT,25.00,10\n"
    )


def test_dry_run_writes_nothing(category, piece):
    report = catalog_imports.dry_run(_good_csv(category, piece))

    assert report["counts"] == {"create": 2, "update": 0, "error": 0}
    assert Item.objects.count() == 0


def test_bad_row_blocks_the_whole_confirm(category, piece):
    csv_text = (
        "sku,name_en,name_bn,category_code,base_uom_code,tracking,standard_cost,reorder_point\n"
        f",Good Item,ভালো পণ্য,{category.code},{piece.code},NONE,10.00,5\n"
        f",Bad Item,,UNKNOWN-CAT,{piece.code},NONE,10.00,5\n"
    )
    report = catalog_imports.dry_run(_csv_file(csv_text))
    assert report["counts"]["error"] == 1

    with pytest.raises(catalog_imports.CatalogImportError):
        catalog_imports.confirm(report["token"], user=None, filename="items.csv")

    assert Item.objects.count() == 0


def test_confirm_creates_items_and_logs_summary(category, piece):
    report = catalog_imports.dry_run(_good_csv(category, piece))

    result = catalog_imports.confirm(report["token"], user=None, filename="items.csv")

    assert result == {"created": 2, "updated": 0, "total": 2}
    assert Item.objects.count() == 2
    log = CatalogImportLog.objects.get()
    assert log.filename == "items.csv"
    assert log.row_count == 2
    assert log.created_count == 2


def test_unicode_bengali_names_survive_round_trip(category, piece):
    report = catalog_imports.dry_run(_good_csv(category, piece))
    catalog_imports.confirm(report["token"], user=None, filename="items.csv")

    item = Item.objects.get(name_i18n__en="Cement Bag")
    assert item.name_i18n["bn"] == "সিমেন্ট ব্যাগ"


def test_update_matches_on_sku(category, piece):
    existing = Item.objects.create(
        sku="EXIST-1", name_i18n={"en": "Old Name"}, category=category, base_uom=piece
    )
    csv_text = (
        "sku,name_en,name_bn,category_code,base_uom_code,tracking,standard_cost,reorder_point\n"
        f"{existing.sku},New Name,,{category.code},{piece.code},NONE,20.00,8\n"
    )
    report = catalog_imports.dry_run(_csv_file(csv_text))
    assert report["counts"] == {"create": 0, "update": 1, "error": 0}

    catalog_imports.confirm(report["token"], user=None, filename="items.csv")

    existing.refresh_from_db()
    assert existing.name_i18n["en"] == "New Name"


def test_unknown_category_code_is_an_error_not_autocreate(piece):
    csv_text = (
        "sku,name_en,name_bn,category_code,base_uom_code,tracking,standard_cost,reorder_point\n"
        f",Widget,,DOES-NOT-EXIST,{piece.code},NONE,,\n"
    )
    report = catalog_imports.dry_run(_csv_file(csv_text))
    assert report["rows"][0]["status"] == "error"
    assert "category_code" in report["rows"][0]["errors"]
    assert not Category.objects.filter(code="DOES-NOT-EXIST").exists()


def test_over_5000_rows_rejected_cleanly(category, piece):
    header = "sku,name_en,name_bn,category_code,base_uom_code,tracking,standard_cost,reorder_point\n"
    row = f",Widget,,{category.code},{piece.code},NONE,,\n"
    csv_text = header + row * 5001

    with pytest.raises(catalog_imports.CatalogImportError):
        catalog_imports.dry_run(_csv_file(csv_text))


def test_packaging_column_creates_item_packaging(category, piece):
    csv_text = (
        "sku,name_en,name_bn,category_code,base_uom_code,tracking,standard_cost,reorder_point,pkg_Box of 100\n"
        f",Pen,,{category.code},{piece.code},NONE,,,100\n"
    )
    report = catalog_imports.dry_run(_csv_file(csv_text))
    catalog_imports.confirm(report["token"], user=None, filename="items.csv")

    item = Item.objects.get(name_i18n__en="Pen")
    packaging = item.packagings.get()
    assert packaging.name_i18n["en"] == "Box of 100"
    assert packaging.qty_in_base == 100


def test_expired_or_unknown_token_rejected():
    with pytest.raises(catalog_imports.CatalogImportError):
        catalog_imports.confirm("does-not-exist", user=None, filename="items.csv")
