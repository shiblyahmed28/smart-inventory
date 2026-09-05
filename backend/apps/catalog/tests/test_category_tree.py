import pytest

from apps.catalog.models import Category

pytestmark = pytest.mark.django_db


def test_category_path_built_from_ancestors():
    electrical = Category.objects.create(code="ELEC", name_i18n={"en": "Electrical"})
    cable = Category.objects.create(code="CABLE", name_i18n={"en": "Cable"}, parent=electrical)

    assert electrical.path == "ELEC"
    assert cable.path == "ELEC/CABLE"


def test_category_rename_cascades_to_descendant_paths():
    root = Category.objects.create(code="ELEC", name_i18n={"en": "Electrical"})
    child = Category.objects.create(code="CABLE", name_i18n={"en": "Cable"}, parent=root)
    grandchild = Category.objects.create(
        code="COPPER", name_i18n={"en": "Copper"}, parent=child
    )

    root.code = "ELECTRICAL"
    root.save()

    child.refresh_from_db()
    grandchild.refresh_from_db()
    assert child.path == "ELECTRICAL/CABLE"
    assert grandchild.path == "ELECTRICAL/CABLE/COPPER"


def test_category_descendants_and_ancestors():
    root = Category.objects.create(code="ELEC", name_i18n={"en": "Electrical"})
    child = Category.objects.create(code="CABLE", name_i18n={"en": "Cable"}, parent=root)
    grandchild = Category.objects.create(
        code="COPPER", name_i18n={"en": "Copper"}, parent=child
    )

    assert list(root.descendants()) == [child, grandchild]
    assert grandchild.ancestors() == [root, child]
