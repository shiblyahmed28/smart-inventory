import pytest
from django.core.exceptions import ValidationError

from apps.locations.models import Location, Warehouse

pytestmark = pytest.mark.django_db


def _name(code):
    return {"en": code}


@pytest.fixture
def four_level_tree():
    wh = Warehouse.objects.create(code="WH-A", name_i18n=_name("Warehouse A"))
    zone = Location.objects.create(
        warehouse=wh, code="ZONE-1", name_i18n=_name("Zone 1"), kind=Location.ZONE
    )
    rack = Location.objects.create(
        warehouse=wh, parent=zone, code="RACK-03", name_i18n=_name("Rack 3"), kind=Location.RACK
    )
    shelf = Location.objects.create(
        warehouse=wh, parent=rack, code="SHELF-1", name_i18n=_name("Shelf 1"), kind=Location.SHELF
    )
    bin_ = Location.objects.create(
        warehouse=wh, parent=shelf, code="BIN-1", name_i18n=_name("Bin 1"), kind=Location.BIN
    )
    return wh, zone, rack, shelf, bin_


def test_path_values_reflect_full_ancestry(four_level_tree):
    wh, zone, rack, shelf, bin_ = four_level_tree

    assert zone.path == "WH-A/ZONE-1"
    assert rack.path == "WH-A/ZONE-1/RACK-03"
    assert shelf.path == "WH-A/ZONE-1/RACK-03/SHELF-1"
    assert bin_.path == "WH-A/ZONE-1/RACK-03/SHELF-1/BIN-1"


def test_descendants_returns_only_the_subtree(four_level_tree):
    wh, zone, rack, shelf, bin_ = four_level_tree

    assert set(zone.descendants()) == {rack, shelf, bin_}
    assert set(rack.descendants()) == {shelf, bin_}
    assert set(bin_.descendants()) == set()


def test_ancestors_returns_chain_from_root_to_parent(four_level_tree):
    wh, zone, rack, shelf, bin_ = four_level_tree

    assert list(bin_.ancestors()) == [zone, rack, shelf]
    assert list(zone.ancestors()) == []


def test_cross_warehouse_parent_rejected(four_level_tree):
    wh, zone, rack, shelf, bin_ = four_level_tree
    other_wh = Warehouse.objects.create(code="WH-B", name_i18n=_name("Warehouse B"))
    orphan = Location(
        warehouse=other_wh, parent=zone, code="ZONE-X", name_i18n=_name("Zone X"), kind=Location.ZONE
    )

    with pytest.raises(ValidationError):
        orphan.full_clean()


def test_virtual_location_with_warehouse_parent_rejected(four_level_tree):
    wh, zone, rack, shelf, bin_ = four_level_tree
    virtual = Location(
        warehouse=None, parent=zone, code="TRANSIT", name_i18n=_name("Transit"), kind=Location.TRANSIT
    )

    with pytest.raises(ValidationError):
        virtual.full_clean()


def test_renaming_mid_level_node_updates_descendant_paths(four_level_tree):
    wh, zone, rack, shelf, bin_ = four_level_tree

    rack.code = "RACK-99"
    rack.save()

    shelf.refresh_from_db()
    bin_.refresh_from_db()
    assert rack.path == "WH-A/ZONE-1/RACK-99"
    assert shelf.path == "WH-A/ZONE-1/RACK-99/SHELF-1"
    assert bin_.path == "WH-A/ZONE-1/RACK-99/SHELF-1/BIN-1"


def test_virtual_location_has_no_warehouse_prefix_in_path():
    transit = Location.objects.create(
        warehouse=None, code="TRANSIT", name_i18n=_name("Transit"), kind=Location.TRANSIT
    )

    assert transit.path == "TRANSIT"
